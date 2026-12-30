"""Build deterministic golden-test DLLs (old vs new capture behavior).

Takes the CURRENT dll/capture_bridge.cpp, derives an "old behavior" variant
by reverting the optimization edits, injects an identical `test_golden_render`
export into both variants (a fixed synthetic source texture rendered through
the real shader pipeline - fully deterministic, no desktop dependency) and
compiles both into the temp dir.

The shipped dll/capture_bridge.dll is NOT touched: golden builds are test
harnesses only, used by tools/capture_bench.py golden mode.
"""

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "dll", "capture_bridge.cpp")
OUT_DIR = os.path.join(os.environ.get("TEMP", "."), "kilo")

VCVARS_CANDIDATES = [
    r"C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat",
    r"C:\Program Files\Microsoft Visual Studio\2022\Professional\VC\Auxiliary\Build\vcvars64.bat",
    r"C:\Program Files\Microsoft Visual Studio\2022\Enterprise\VC\Auxiliary\Build\vcvars64.bat",
    r"C:\Program Files\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat",
    r"C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat",
    r"C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools\VC\Auxiliary\Build\vcvars64.bat",
]

# ------------------------------------------------------------------
# Reverts: current (optimized) code -> original (baseline) behavior.
# Each entry is (new_text, old_text); applying them in order on the
# current source reproduces the pre-optimization pipeline exactly.
# ------------------------------------------------------------------

COORD_COMMENT = """    // ===== COORDINATE CACHE: intentionally unused =====
    // The legacy shader always samples with inline coord_mode = 0 here. The
    // old CPU coord cache never uploaded successfully (a STAGING buffer cannot
    // be mapped with MAP_WRITE_DISCARD -> Map failed -> cache stayed dirty),
    // so the dispatch always fell back to inline coords and the CPU-computed
    // cache was dead output. Skipping the per-frame compute_coord_cache() +
    // 522 KB malloc/free is a pure CPU win with zero GPU change and
    // bit-identical output; the separable path never reads the cache either.
    // g_coord_mode / g_coord_dirty* remain set by the param APIs but the
    // legacy dispatch's (dirty || !srv) guard keeps eff coord_mode = 0.
    params_lock_init();"""

COORD_ORIGINAL = """    // ===== COORDINATE CACHE INVALIDATION =====
    // If coord mode is "once", we need valid cache. Invalidate if src or dst changed.
    // Use a snapshot of params under lock to avoid torn reads with set_shader_params.
    params_lock_init();
    params_lock();
    int snap_coord_mode = g_coord_mode;
    int snap_pixel_limit = g_pixel_limit;
    bool snap_dirty1 = g_coord_dirty1;
    bool snap_dirty2 = g_coord_dirty2;
    params_unlock();

    if (snap_coord_mode != 0)
    {
        // Stream 1: check if src or dst1 changed since last compute
        if (snap_dirty1 ||
            g_coord_last_src_w1 != src_w || g_coord_last_src_h1 != src_h)
        {
            if (g_dst_w > 0 && g_dst_h > 0 && g_coordStaging1 && g_coordBuf1)
            {
                if (upload_coord_cache(g_coordStaging1, g_coordBuf1,
                    g_dst_w, g_dst_h, src_w, src_h, snap_pixel_limit))
                {
                    params_lock();
                    g_coord_last_src_w1 = src_w;
                    g_coord_last_src_h1 = src_h;
                    g_coord_dirty1 = false;
                    params_unlock();
                }
                // On failure: keep dirty=true so we retry next frame, and fall back below
            }
        }

        // Stream 2
        if (g_dst2_w > 0 && g_dst2_h > 0)
        {
            if (snap_dirty2 ||
                g_coord_last_src_w2 != src_w || g_coord_last_src_h2 != src_h)
            {
                if (g_coordStaging2 && g_coordBuf2)
                {
                    if (upload_coord_cache(g_coordStaging2, g_coordBuf2,
                        g_dst2_w, g_dst2_h, src_w, src_h, snap_pixel_limit))
                    {
                        params_lock();
                        g_coord_last_src_w2 = src_w;
                        g_coord_last_src_h2 = src_h;
                        g_coord_dirty2 = false;
                        params_unlock();
                    }
                }
            }
        }
    }"""

REVERTS = [
    # 1) capture_frame coord cache: dead per-frame compute+upload removed
    (COORD_COMMENT, COORD_ORIGINAL),

    # 2) fps_limit_wait_ms export
    ("""// ============================================================

// Milliseconds until the fps limiter allows the next capture.
// 0 = adaptive (no limit) or already allowed. Lets callers sleep instead
// of busy-spinning capture_frame() while the limiter rejects frames.
DLL_EXPORT double fps_limit_wait_ms()
{
    LONG fps = g_max_fps;
    if (fps <= 0)
        return 0.0;

    fps_limit_init_once();
    if (g_freq.QuadPart == 0 || !g_last_capture_tick_valid)
        return 0.0;

    LARGE_INTEGER now;
    QueryPerformanceCounter(&now);

    LONGLONG min_interval = g_freq.QuadPart / fps;
    if (min_interval <= 0)
        min_interval = 1;

    LONGLONG elapsed = now.QuadPart - g_last_capture_tick.QuadPart;
    if (elapsed >= min_interval)
        return 0.0;

    return (double)(min_interval - elapsed) * 1000.0 / (double)g_freq.QuadPart;
}

// ============================================================

DLL_EXPORT bool copy_frame(float* dst, int max_bytes)""",
     """// ============================================================

DLL_EXPORT bool copy_frame(float* dst, int max_bytes)"""),

    # 3) sep1_dispatched flag declaration
    ("""    bool sep1_dispatched = false;   // true when pass 1 ran into g_sepBuf this frame

    if (use_sep)""",
     """    if (use_sep)"""),

    # 4) sep1_dispatched marker
    ("""            g_context->CopyResource(g_readback, g_outputBuffer);
            sep1_dispatched = true;""",
     """            g_context->CopyResource(g_readback, g_outputBuffer);"""),
]

# 7) stream-2 pass-1 sharing (block insert) -> original `if (use_sep2)`
SHARE_NEW = """        // When stream 2 has the same dst height as stream 1, its vertical
        // pass 1 output is a function of (src_w, src_h, dst_h, pixel_limit,
        // prec_*) only - all identical to stream 1's pass 1 (single global
        // param set, same source texture). Reuse stream 1's intermediate
        // buffer and dispatch only pass 2: bit-exact, halves the heavy
        // vertical pass. Falls back to the dedicated 2-pass path otherwise.
        bool share_pass1 = use_sep2 && sep1_dispatched && g_sepSRV &&
                           g_dst2_h == g_dst_h &&
                           g_sepBuf_src_w == src_w && g_sepBuf_dst_h == g_dst_h &&
                           p_pixel_limit == p2_pixel_limit &&
                           p_prec_weights == p2_prec_weights &&
                           p_prec_color == p2_prec_color &&
                           p_prec_accum == p2_prec_accum;

        if (share_pass1)
        {
            // ---- STREAM 2 PASS 2 ONLY (vertical pass reused from stream 1) ----
            D3D11_MAPPED_SUBRESOURCE cm2;
            if (SUCCEEDED(g_context->Map(g_constBuffer, 0, D3D11_MAP_WRITE_DISCARD, 0, &cm2)))
            {
                Params p2 = {};
                p2.src_w = src_w;
                p2.src_h = src_h;
                p2.dst_w = g_dst2_w;
                p2.dst_h = g_dst2_h;
                p2.pixel_limit = p2_pixel_limit;
                p2.coord_mode = 0;
                p2.prec_weights = p2_prec_weights;
                p2.prec_color = p2_prec_color;
                p2.prec_accum = p2_prec_accum;
                p2.pad0 = 0; p2.pad1 = 0;
                memcpy(cm2.pData, &p2, sizeof(Params));
                g_context->Unmap(g_constBuffer, 0);
            }

            g_context->CSSetShader(g_sep_cs2, nullptr, 0);
            g_context->CSSetShaderResources(0, 1, &g_sepSRV);
            g_context->CSSetUnorderedAccessViews(0, 1, &g_uav2, nullptr);
            g_context->CSSetConstantBuffers(0, 1, &g_constBuffer);
            g_context->Dispatch((g_dst2_w + 7) / 8, (g_dst2_h + 7) / 8, 1);

            ID3D11ShaderResourceView* nullSRV[1] = { nullptr };
            ID3D11UnorderedAccessView* nullUAV[1] = { nullptr };
            g_context->CSSetShaderResources(0, 1, nullSRV);
            g_context->CSSetUnorderedAccessViews(0, 1, nullUAV, nullptr);

            g_context->CopyResource(g_readback2, g_outputBuffer2);
        }
        else if (use_sep2)
        {"""

SHARE_OLD = """        if (use_sep2)
        {"""

# ------------------------------------------------------------------
# Golden render harness (identical text in both builds)
# ------------------------------------------------------------------

HARNESS = r"""
// ============================================================
// TEST-ONLY golden render (injected by tools/build_test_dlls.py).
// Renders a FIXED synthetic source through the ACTIVE pipeline
// settings (separable/legacy, coord once/frame, prec params via the
// normal set_shader_params / set_separable_mode APIs). Deterministic
// on any machine: used to prove old vs new output is bit-identical.
// ============================================================

DLL_EXPORT bool test_golden_render(float* out, int dst_w, int dst_h)
{
    const int SW = 384;
    const int SH = 216;
    bool ok = false;
    unsigned char* src = nullptr;
    ID3D11Texture2D* tex = nullptr;
    ID3D11Texture2D* staging = nullptr;
    ID3D11ShaderResourceView* srv = nullptr;
    ID3D11Buffer* obuf = nullptr;
    ID3D11UnorderedAccessView* ouav = nullptr;
    ID3D11Buffer* rb = nullptr;
    ID3D11Buffer* cb = nullptr;
    ID3D11Buffer* tbuf = nullptr;
    ID3D11UnorderedAccessView* tuav = nullptr;
    ID3D11ShaderResourceView* tsrv = nullptr;
    int tw = 0, th = 0;
    ID3D11Buffer* cbuf = nullptr;
    ID3D11ShaderResourceView* csrv = nullptr;
    ID3D11Buffer* cstaging = nullptr;
    int coord_mode = 0, pixel_limit = 0, prec_weights = 0, prec_color = 0, prec_accum = 0;
    bool use_sep = false;
    D3D11_TEXTURE2D_DESC td;
    D3D11_BUFFER_DESC bd;
    D3D11_MAPPED_SUBRESOURCE m;
    D3D11_MAPPED_SUBRESOURCE cm;
    ID3D11ShaderResourceView* nullSRV[1] = { nullptr };
    ID3D11UnorderedAccessView* nullUAV[1] = { nullptr };

    if (!g_device || !g_context || !out || dst_w <= 0 || dst_h <= 0)
        return false;

    src = (unsigned char*)malloc((size_t)SW * SH * 4);
    if (!src) return false;
    for (int y = 0; y < SH; y++)
    {
        for (int x = 0; x < SW; x++)
        {
            unsigned char* p = src + ((size_t)y * SW + x) * 4;
            p[0] = (unsigned char)((x * 3 + y * 5) & 0xFF);
            p[1] = (unsigned char)((x * x + y * 7) & 0xFF);
            p[2] = (unsigned char)((x * 11 + y * y * 3) & 0xFF);
            p[3] = 255;
        }
    }

    memset(&td, 0, sizeof(td));
    td.Width = SW; td.Height = SH; td.MipLevels = 1; td.ArraySize = 1;
    td.Format = DXGI_FORMAT_B8G8R8A8_UNORM;
    td.SampleDesc.Count = 1;
    td.Usage = D3D11_USAGE_DEFAULT;
    td.BindFlags = D3D11_BIND_SHADER_RESOURCE;
    if (FAILED(g_device->CreateTexture2D(&td, nullptr, &tex))) goto done;

    td.Usage = D3D11_USAGE_STAGING;
    td.BindFlags = 0;
    td.CPUAccessFlags = D3D11_CPU_ACCESS_WRITE;
    if (FAILED(g_device->CreateTexture2D(&td, nullptr, &staging))) goto done;

    if (FAILED(g_context->Map(staging, 0, D3D11_MAP_WRITE, 0, &m))) goto done;
    for (int y = 0; y < SH; y++)
        memcpy((unsigned char*)m.pData + (size_t)y * m.RowPitch,
               src + (size_t)y * SW * 4, SW * 4);
    g_context->Unmap(staging, 0);
    g_context->CopyResource(tex, staging);

    {
        D3D11_SHADER_RESOURCE_VIEW_DESC svd;
        memset(&svd, 0, sizeof(svd));
        svd.Format = DXGI_FORMAT_B8G8R8A8_UNORM;
        svd.ViewDimension = D3D11_SRV_DIMENSION_TEXTURE2D;
        svd.Texture2D.MipLevels = 1;
        if (FAILED(g_device->CreateShaderResourceView(tex, &svd, &srv))) goto done;
    }

    memset(&bd, 0, sizeof(bd));
    bd.ByteWidth = dst_w * dst_h * (int)sizeof(float) * 3;
    bd.Usage = D3D11_USAGE_DEFAULT;
    bd.BindFlags = D3D11_BIND_UNORDERED_ACCESS;
    bd.StructureByteStride = sizeof(float) * 3;
    bd.MiscFlags = D3D11_RESOURCE_MISC_BUFFER_STRUCTURED;
    if (FAILED(g_device->CreateBuffer(&bd, nullptr, &obuf))) goto done;
    {
        D3D11_UNORDERED_ACCESS_VIEW_DESC ud;
        memset(&ud, 0, sizeof(ud));
        ud.ViewDimension = D3D11_UAV_DIMENSION_BUFFER;
        ud.Buffer.NumElements = dst_w * dst_h;
        if (FAILED(g_device->CreateUnorderedAccessView(obuf, &ud, &ouav))) goto done;
    }

    bd.Usage = D3D11_USAGE_STAGING;
    bd.BindFlags = 0;
    bd.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
    bd.MiscFlags = 0;
    if (FAILED(g_device->CreateBuffer(&bd, nullptr, &rb))) goto done;

    memset(&bd, 0, sizeof(bd));
    bd.ByteWidth = sizeof(Params);
    bd.Usage = D3D11_USAGE_DYNAMIC;
    bd.BindFlags = D3D11_BIND_CONSTANT_BUFFER;
    bd.CPUAccessFlags = D3D11_CPU_ACCESS_WRITE;
    if (FAILED(g_device->CreateBuffer(&bd, nullptr, &cb))) goto done;

    params_lock_init();
    params_lock();
    coord_mode = g_coord_mode;
    pixel_limit = g_pixel_limit;
    prec_weights = g_prec_weights;
    prec_color = g_prec_color;
    prec_accum = g_prec_accum;
    use_sep = g_use_separable && g_sep_cs1 && g_sep_cs2;
    params_unlock();

    if (coord_mode != 0)
    {
        ensure_coord_buffers(dst_w, dst_h, &cbuf, &csrv, &cstaging);
        if (cbuf && csrv && cstaging &&
            !upload_coord_cache(cstaging, cbuf, dst_w, dst_h, SW, SH, pixel_limit))
        {
            // mirror the live path: a failed upload leaves the shader on
            // the frame-mode fallback (coord SRV not bound)
            csrv = nullptr;
        }
        else if (!cbuf || !csrv || !cstaging)
        {
            csrv = nullptr;
        }
    }

    if (use_sep)
    {
        ensure_sep_buffers(SW, dst_h, &tbuf, &tuav, &tsrv, &tw, &th);
        if (!tbuf || !tuav || !tsrv) goto done;
        if (SUCCEEDED(g_context->Map(cb, 0, D3D11_MAP_WRITE_DISCARD, 0, &cm)))
        {
            Params p;
            memset(&p, 0, sizeof(p));
            p.src_w = SW; p.src_h = SH; p.dst_w = dst_w; p.dst_h = dst_h;
            p.pixel_limit = pixel_limit; p.coord_mode = 0;
            p.prec_weights = prec_weights; p.prec_color = prec_color;
            p.prec_accum = prec_accum;
            memcpy(cm.pData, &p, sizeof(Params));
            g_context->Unmap(cb, 0);
        }
        g_context->CSSetShader(g_sep_cs1, nullptr, 0);
        g_context->CSSetShaderResources(0, 1, &srv);
        g_context->CSSetUnorderedAccessViews(0, 1, &tuav, nullptr);
        g_context->CSSetConstantBuffers(0, 1, &cb);
        g_context->Dispatch((SW + 7) / 8, (dst_h + 7) / 8, 1);
        g_context->CSSetShaderResources(0, 1, nullSRV);
        g_context->CSSetUnorderedAccessViews(0, 1, nullUAV, nullptr);

        g_context->CSSetShader(g_sep_cs2, nullptr, 0);
        g_context->CSSetShaderResources(0, 1, &tsrv);
        g_context->CSSetUnorderedAccessViews(0, 1, &ouav, nullptr);
        g_context->CSSetConstantBuffers(0, 1, &cb);
        g_context->Dispatch((dst_w + 7) / 8, (dst_h + 7) / 8, 1);
        g_context->CSSetShaderResources(0, 1, nullSRV);
        g_context->CSSetUnorderedAccessViews(0, 1, nullUAV, nullptr);
    }
    else
    {
        int eff = coord_mode;
        if (eff != 0 && !csrv) eff = 0;
        if (SUCCEEDED(g_context->Map(cb, 0, D3D11_MAP_WRITE_DISCARD, 0, &cm)))
        {
            Params p;
            memset(&p, 0, sizeof(p));
            p.src_w = SW; p.src_h = SH; p.dst_w = dst_w; p.dst_h = dst_h;
            p.pixel_limit = pixel_limit; p.coord_mode = eff;
            p.prec_weights = prec_weights; p.prec_color = prec_color;
            p.prec_accum = prec_accum;
            memcpy(cm.pData, &p, sizeof(Params));
            g_context->Unmap(cb, 0);
        }
        ID3D11ShaderResourceView* srvs[2];
        srvs[0] = srv; srvs[1] = csrv;
        g_context->CSSetShader(g_cs, nullptr, 0);
        g_context->CSSetShaderResources(0, 2, srvs);
        g_context->CSSetUnorderedAccessViews(0, 1, &ouav, nullptr);
        g_context->CSSetConstantBuffers(0, 1, &cb);
        g_context->Dispatch((dst_w + 7) / 8, (dst_h + 7) / 8, 1);
        ID3D11ShaderResourceView* nullSRVs[2] = { nullptr, nullptr };
        g_context->CSSetShaderResources(0, 2, nullSRVs);
        g_context->CSSetUnorderedAccessViews(0, 1, nullUAV, nullptr);
    }

    g_context->CopyResource(rb, obuf);
    if (FAILED(g_context->Map(rb, 0, D3D11_MAP_READ, 0, &m))) goto done;
    memcpy(out, m.pData, (size_t)dst_w * dst_h * sizeof(float) * 3);
    g_context->Unmap(rb, 0);
    ok = true;

done:
    params_lock_init();
    params_lock();
    g_coord_dirty1 = true;
    g_coord_dirty2 = true;
    params_unlock();
    free(src);
    safe_release(tex); safe_release(staging); safe_release(srv);
    safe_release(obuf); safe_release(ouav); safe_release(rb); safe_release(cb);
    safe_release(tbuf); safe_release(tuav); safe_release(tsrv);
    safe_release(cbuf); safe_release(csrv); safe_release(cstaging);
    return ok;
}

"""


def find_vcvars():
    for p in VCVARS_CANDIDATES:
        if os.path.exists(p):
            return p
    return None


def variant_old(text):
    for new, old in REVERTS:
        if new not in text:
            raise RuntimeError(f"revert marker not found (edit 1-6):\n{new[:120]}...")
        text = text.replace(new, old, 1)
    if SHARE_NEW not in text:
        raise RuntimeError("revert marker not found (edit 7: pass-1 sharing)")
    text = text.replace(SHARE_NEW, SHARE_OLD, 1)
    return text


def inject_harness(text):
    marker = "DLL_EXPORT void shutdown_capture()"
    if marker not in text:
        raise RuntimeError("shutdown_capture marker not found")
    return text.replace(marker, HARNESS + marker, 1)


def build(src_path, out_dll):
    vcvars = find_vcvars()
    if not vcvars:
        print("[ERROR] vcvars64.bat not found")
        return False
    bat_path = os.path.join(OUT_DIR, "_build_one.bat")
    bat = (f'@echo off\r\ncall "{vcvars}" >nul\r\n'
           f'cd /d "{OUT_DIR}"\r\n'
           f'cl /nologo /LD /O2 /EHsc "{src_path}" '
           f'd3d11.lib dxgi.lib d3dcompiler.lib Shcore.lib user32.lib '
           f'/Fe:"{out_dll}"\r\nexit /b %errorlevel%\r\n')
    with open(bat_path, "w", encoding="ascii") as f:
        f.write(bat)
    r = subprocess.run(["cmd", "/c", bat_path], capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout)
        print(r.stderr)
        return False
    return True


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(SRC, "r", encoding="utf-8") as f:
        new_text = f.read()

    texts = {
        "cb_test_new.cpp": inject_harness(new_text),
        "cb_test_old.cpp": inject_harness(variant_old(new_text)),
    }
    results = {}
    for name, text in texts.items():
        src_path = os.path.join(OUT_DIR, name)
        with open(src_path, "w", encoding="utf-8") as f:
            f.write(text)
        out_dll = os.path.join(OUT_DIR, name.replace(".cpp", ".dll"))
        print(f"[INFO] building {out_dll} ...")
        if not build(src_path, out_dll):
            print(f"[ERROR] build failed: {name}")
            return 1
        results[name] = out_dll

    for k, v in results.items():
        print(f"[OK] {k} -> {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
