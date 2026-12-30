/*
 * spectr_proc_gpu.cpp - D3D11 compute backend for spectr_proc.dll.
 *
 * Adds the GPU mode of the processing pipeline. All math runs in HLSL float
 * (32-bit) - the pipeline is capped at fp32 on both CPU and GPU. The kernels
 * execute the SAME float32 formulas as the CPU exports (spectr_proc.cpp);
 * shader resources are bound via reflection (HLSL assigns t-registers per
 * entry point, not per global declaration order), so every SRV lands where
 * its kernel expects it.
 *
 * CPU/GPU agreement: bit-identical on stages without division/pow except
 * for possible FMA contraction; GPU division is approximate and HLSL pow
 * differs from powf, so the guaranteed parity is max-abs <= 1e-5 per stage
 * and <= 1 LSB on the uint8 tail (enforced by the bridge self-test and
 * tests/test_proc_dll_parity.py). Interp slopes are precomputed on the CPU
 * in float32 (like the CPU kernels) to avoid GPU reciprocal error.
 *
 * Device: default adapter; on failure falls back to D3D11 WARP (software),
 * so GPU mode is always available. Device + context are serialized with a
 * mutex (both stream threads may call concurrently). ambilight keeps its
 * edge-color/weight computation on the CPU (shared spx_* helpers, identical
 * on both backends) and runs only the per-pixel blend on the GPU. LUT
 * buffers are cached per host pointer (the app replaces LUTs with new
 * arrays and the Python bridge keeps a strong reference).
 */

#include <d3d11.h>
#include <d3dcompiler.h>
#include <windows.h>

#include <cmath>
#include <cstdint>
#include <cstring>
#include <mutex>
#include <vector>

#include "spectr_proc_internal.h"

#define SP_API extern "C" __declspec(dllexport)

namespace {

/* ------------------------------------------------------------------ HLSL */

const char* g_hlsl = R"HL(
StructuredBuffer<float> fin     : register(t0);   // frame
StructuredBuffer<float> ta      : register(t1);   // nits / xp / ytop
StructuredBuffer<float> tb      : register(t2);   // curves / ybot
StructuredBuffer<float> tc      : register(t3);   // slopes / xleft
StructuredBuffer<float> td      : register(t4);   // (spare) / xright
StructuredBuffer<float> lut     : register(t5);   // LUT grid ((S+1)^3 * 3)
StructuredBuffer<float> gmap    : register(t6);   // gain map / edge colors
RWStructuredBuffer<float> fout  : register(u0);
RWStructuredBuffer<uint>  fout8 : register(u1);

cbuffer P : register(b0) {
    uint  total;
    uint  a0, a1, a2;
    float f0, f1, f2, f3;
};

#define NUMTHREADS 64

/* fp32 interp identical to the CPU InterpTables::eval with the PRECOMPUTED
 * float32 slope table; first i with x < xs[i+1] wins, else ys[nn-1] */
float interp_at(float x, StructuredBuffer<float> xs, StructuredBuffer<float> ys,
                StructuredBuffer<float> sls, int base, int nn)
{
    if (x < xs[0]) return ys[base];
    for (int i = 0; i < nn - 1; i = i + 1) {
        if (x < xs[i + 1]) {
            float dx0 = xs[i];
            return (sls[base + i] * (x - dx0)) + ys[base + i];
        }
    }
    return ys[base + nn - 1];
}

[numthreads(NUMTHREADS, 1, 1)]
void pqMain(uint3 id : SV_DispatchThreadID)
{
    if (id.x >= total) return;
    float x = fin[id.x] * 80.0;
    x = clamp(x, 0.0, 10000.0);
    int ch = (int)(id.x % 3u);
    int nn = (int)a0;
    int base = a1 == 0u ? 0 : ch * nn;
    fout[id.x] = interp_at(x, ta, tb, tc, base, nn);
}

[numthreads(NUMTHREADS, 1, 1)]
void clipMain(uint3 id : SV_DispatchThreadID)
{
    if (id.x >= total) return;
    float v = fin[id.x] * 80.0;
    v = clamp(v, 0.0, f0);
    v = v / f0;
    if (a0 != 0u) v = pow(v, f1);
    fout[id.x] = v;
}

[numthreads(NUMTHREADS, 1, 1)]
void gammaMain(uint3 id : SV_DispatchThreadID)
{
    if (id.x >= total) return;
    fout[id.x] = pow(fin[id.x], f0);
}

[numthreads(NUMTHREADS, 1, 1)]
void customMain(uint3 id : SV_DispatchThreadID)
{
    if (id.x >= total) return;
    float x = fin[id.x];
    int ch = (int)(id.x % 3u);
    int nn = 64;
    if (a0 == 0u) {
        fout[id.x] = interp_at(x, ta, tb, tc, 0, nn);
    } else {
        fout[id.x] = interp_at(x, ta, tb, tc, ch * nn, nn);
    }
}

[numthreads(NUMTHREADS, 1, 1)]
void lutMain(uint3 id : SV_DispatchThreadID)
{
    if (id.x >= total) return;
    int S = (int)a0;
    int S1 = S + 1;
    int p = (int)(id.x / 3u);
    int ch = (int)(id.x % 3u);
    int i0v[3], i1v[3];
    float fr[3];
    [unroll]
    for (int c = 0; c < 3; c = c + 1) {
        float pos = fin[p * 3 + c] * (float)S;
        float i0f = floor(pos);
        int iv = clamp((int)i0f, 0, S);
        i0v[c] = iv;
        i1v[c] = min(iv + 1, S);
        fr[c] = pos - i0f;
    }
    float x = fr[0], y = fr[1], z = fr[2];
    float one_x = 1.0 - x, one_y = 1.0 - y, one_z = 1.0 - z;
    int ix0 = i0v[0], ix1 = i1v[0];
    int iy0 = i0v[1], iy1 = i1v[1];
    int iz0 = i0v[2], iz1 = i1v[2];
    float c000 = lut[((ix0 * S1 + iy0) * S1 + iz0) * 3 + ch];
    float c100 = lut[((ix1 * S1 + iy0) * S1 + iz0) * 3 + ch];
    float c010 = lut[((ix0 * S1 + iy1) * S1 + iz0) * 3 + ch];
    float c110 = lut[((ix1 * S1 + iy1) * S1 + iz0) * 3 + ch];
    float c001 = lut[((ix0 * S1 + iy0) * S1 + iz1) * 3 + ch];
    float c101 = lut[((ix1 * S1 + iy0) * S1 + iz1) * 3 + ch];
    float c011 = lut[((ix0 * S1 + iy1) * S1 + iz1) * 3 + ch];
    float c111 = lut[((ix1 * S1 + iy1) * S1 + iz1) * 3 + ch];
    float c00 = (c000 * one_x) + (c100 * x);
    float c01 = (c001 * one_x) + (c101 * x);
    float c10 = (c010 * one_x) + (c110 * x);
    float c11 = (c011 * one_x) + (c111 * x);
    float c0 = (c00 * one_y) + (c10 * y);
    float c1 = (c01 * one_y) + (c11 * y);
    fout[id.x] = (c0 * one_z) + (c1 * z);
}

[numthreads(NUMTHREADS, 1, 1)]
void satMain(uint3 id : SV_DispatchThreadID)
{
    if (id.x >= total) return;
    int p = (int)(id.x / 3u) * 3;
    float c0 = fin[p], c1 = fin[p + 1], c2 = fin[p + 2];
    float luma = ((c0 * 0.2126) + (c1 * 0.7152)) + (c2 * 0.0722);
    fout[id.x] = luma + ((fin[id.x] - luma) * f0);
}

[numthreads(NUMTHREADS, 1, 1)]
void mulClipMain(uint3 id : SV_DispatchThreadID)
{
    if (id.x >= total) return;
    fout[id.x] = clamp(fin[id.x] * f0, 0.0, 1.0);
}

[numthreads(NUMTHREADS, 1, 1)]
void mulMapMain(uint3 id : SV_DispatchThreadID)
{
    if (id.x >= total) return;
    int p = (int)(id.x / 3u);
    fout[id.x] = clamp(fin[id.x] * gmap[p], 0.0, 1.0);
}

[numthreads(NUMTHREADS, 1, 1)]
void u8Main(uint3 id : SV_DispatchThreadID)
{
    if (id.x >= total) return;
    float y = fin[id.x] * 255.0;
    y = (y < 0.0) ? 0.0 : y;     /* frames are clipped >= 0 */
    uint t = (uint)y;            /* truncate toward zero */
    fout8[id.x] = t & 255u;
}

/* a0=h a1=w a2=dx f0=dy; ta=ytop(h) tb=ybot(h) tc=xleft(w) td=xright(w);
   gmap = packed edge colors [top(w*3)|bot(w*3)|left(h*3)|right(h*3)] */
[numthreads(NUMTHREADS, 1, 1)]
void ambiMain(uint3 id : SV_DispatchThreadID)
{
    if (id.x >= total) return;
    int h = (int)a0, w = (int)a1, dx = (int)a2;
    int dy = (int)f0;
    int elem = (int)id.x;
    int p = elem / 3;
    int ch = elem % 3;
    int y = p / w;
    int x = p % w;
    float yf = (float)y, xf = (float)x;
    bool ymask = (yf < (float)dy) || (yf >= (float)(h - dy));
    bool xmask = (xf < (float)dx) || (xf >= (float)(w - dx));
    if (!(ymask || xmask)) {
        fout[elem] = fin[elem];
        return;
    }
    float sw = ((ta[y] + tb[y]) + tc[x]) + td[x];
    if (sw == 0.0) sw = 1.0;
    float wt = ta[y] / sw, wb = tb[y] / sw;
    float wl = tc[x] / sw, wr = td[x] / sw;
    int nTop = w * 3;
    int nLeft = h * 3;
    float topm = gmap[x * 3 + ch];
    float botm = gmap[nTop + x * 3 + ch];
    float leftm = gmap[2 * nTop + y * 3 + ch];
    float rightm = gmap[2 * nTop + nLeft + y * 3 + ch];
    float t1 = topm * wt, t2 = botm * wb, t3 = leftm * wl, t4 = rightm * wr;
    fout[elem] = ((t1 + t2) + t3) + t4;
}
)HL";

/* ---------------------------------------------------------------- device */

/* SRV slots are explicit in the HLSL source (register(t0..t6)) so per-entry
 * register renumbering cannot reorder them */
enum { SRV_FIN, SRV_TA, SRV_TB, SRV_TC, SRV_TD, SRV_LUT, SRV_GMAP, SRV_COUNT };

struct ShaderInfo {
    ID3D11ComputeShader* cs = nullptr;
};

ID3D11Device* g_dev = nullptr;
ID3D11DeviceContext* g_ctx = nullptr;
bool g_warp = false;
std::mutex g_mu;

struct {
    ShaderInfo pq, clip, gamma, custom, lut, sat, mulclip, mulmap, u8, ambi;
    ID3D11Buffer* cbuf = nullptr;
} g_k;

ID3D11Buffer* g_fbuf = nullptr;               /* DYNAMIC upload, SRV fin */
ID3D11ShaderResourceView* g_fbuf_srv = nullptr;
ID3D11Buffer* g_fout = nullptr;               /* RWStructuredBuffer<float> */
ID3D11UnorderedAccessView* g_fout_uav = nullptr;
ID3D11Buffer* g_fout8 = nullptr;              /* RWStructuredBuffer<uint> */
ID3D11UnorderedAccessView* g_fout8_uav = nullptr;
ID3D11Buffer* g_staging = nullptr;
uint64_t g_cap_floats = 0;

ID3D11Buffer* g_scratch = nullptr;            /* DYNAMIC table uploads */
uint64_t g_scratch_bytes = 0;

/* Cache of scratch SRVs keyed by (float_offset, nfloats). SRVs on a
 * DYNAMIC buffer stay valid across WRITE_DISCARD maps, so per-frame
 * Create/Release churn of up to 5 COM objects per stage call disappears
 * (latency, no behavior change). Dropped whenever g_scratch is recreated. */
struct ScratchSrvEntry {
    uint64_t off, cnt;
    ID3D11ShaderResourceView* srv;
};
static std::vector<ScratchSrvEntry> g_scratch_srvs;

static void clear_scratch_srvs()
{
    for (auto& e : g_scratch_srvs) if (e.srv) e.srv->Release();
    g_scratch_srvs.clear();
}

static ID3D11ShaderResourceView* get_scratch_srv(uint64_t off, uint64_t cnt)
{
    for (auto& e : g_scratch_srvs)
        if (e.off == off && e.cnt == cnt) return e.srv;
    if (g_scratch_srvs.size() >= 64) return nullptr;   /* transient */
    D3D11_SHADER_RESOURCE_VIEW_DESC sv = {};
    sv.Format = DXGI_FORMAT_UNKNOWN;
    sv.ViewDimension = D3D11_SRV_DIMENSION_BUFFER;
    sv.Buffer.FirstElement = (UINT)off;
    sv.Buffer.NumElements = (UINT)cnt;
    ID3D11ShaderResourceView* v = nullptr;
    if (FAILED(g_dev->CreateShaderResourceView(g_scratch, &sv, &v))) return nullptr;
    g_scratch_srvs.push_back({ off, cnt, v });
    return v;
}

ID3D11Buffer* g_lut_buf = nullptr;
ID3D11ShaderResourceView* g_lut_srv = nullptr;
const void* g_lut_key = nullptr;
int g_lut_size = 0;

struct CB {
    uint32_t total, a0, a1, a2;
    float f0, f1, f2, f3;
};

void release_all()
{
#define REL(p) do { if (p) { (p)->Release(); (p) = nullptr; } } while (0)
#define RELSH(s) do { if ((s).cs) { (s).cs->Release(); (s).cs = nullptr; } } while (0)
    RELSH(g_k.pq); RELSH(g_k.clip); RELSH(g_k.gamma); RELSH(g_k.custom);
    RELSH(g_k.lut); RELSH(g_k.sat); RELSH(g_k.mulclip); RELSH(g_k.mulmap);
    RELSH(g_k.u8); RELSH(g_k.ambi);
    REL(g_k.cbuf);
    REL(g_fbuf_srv); REL(g_fbuf);
    REL(g_fout_uav); REL(g_fout);
    REL(g_fout8_uav); REL(g_fout8);
    REL(g_staging);
    clear_scratch_srvs();
    REL(g_scratch);
    REL(g_lut_srv); REL(g_lut_buf);
    REL(g_ctx); REL(g_dev);
#undef RELSH
#undef REL
    g_lut_key = nullptr;
    g_lut_size = 0;
    g_cap_floats = 0;
    g_scratch_bytes = 0;
    g_warp = false;
}

bool create_dev()
{
    if (g_dev) return true;
    UINT flags = 0;
    D3D_FEATURE_LEVEL fl;
    HRESULT hr = D3D11CreateDevice(nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr, flags,
                                   nullptr, 0, D3D11_SDK_VERSION, &g_dev, &fl, &g_ctx);
    if (FAILED(hr)) {
        hr = D3D11CreateDevice(nullptr, D3D_DRIVER_TYPE_WARP, nullptr, flags,
                               nullptr, 0, D3D11_SDK_VERSION, &g_dev, &fl, &g_ctx);
        if (FAILED(hr)) { g_dev = nullptr; g_ctx = nullptr; return false; }
        g_warp = true;
    }
    return true;
}

bool load_entry(const char* name, ShaderInfo& si)
{
    ID3DBlob* code = nullptr;
    ID3DBlob* err = nullptr;
    HRESULT hr = D3DCompile(g_hlsl, strlen(g_hlsl), "spectr_proc_gpu.hlsl",
                            nullptr, nullptr, name, "cs_5_0",
                            D3DCOMPILE_OPTIMIZATION_LEVEL3, 0, &code, &err);
    if (FAILED(hr)) {
        if (err) err->Release();
        return false;
    }
    if (err) err->Release();
    hr = g_dev->CreateComputeShader(code->GetBufferPointer(), code->GetBufferSize(),
                                    nullptr, &si.cs);
    code->Release();
    return SUCCEEDED(hr);
}

bool build_shaders()
{
    if (g_k.pq.cs) return true;
    if (!create_dev()) return false;

    if (!load_entry("pqMain", g_k.pq)) return false;
    if (!load_entry("clipMain", g_k.clip)) return false;
    if (!load_entry("gammaMain", g_k.gamma)) return false;
    if (!load_entry("customMain", g_k.custom)) return false;
    if (!load_entry("lutMain", g_k.lut)) return false;
    if (!load_entry("satMain", g_k.sat)) return false;
    if (!load_entry("mulClipMain", g_k.mulclip)) return false;
    if (!load_entry("mulMapMain", g_k.mulmap)) return false;
    if (!load_entry("u8Main", g_k.u8)) return false;
    if (!load_entry("ambiMain", g_k.ambi)) return false;

    D3D11_BUFFER_DESC bd = {};
    bd.ByteWidth = sizeof(CB);
    /* DYNAMIC + Map(WRITE_DISCARD): a direct CPU write beats
     * UpdateSubresource's internal staging copy on every call */
    bd.Usage = D3D11_USAGE_DYNAMIC;
    bd.BindFlags = D3D11_BIND_CONSTANT_BUFFER;
    bd.CPUAccessFlags = D3D11_CPU_ACCESS_WRITE;
    return SUCCEEDED(g_dev->CreateBuffer(&bd, nullptr, &g_k.cbuf));
}

bool ensure_frame(uint64_t floats)
{
    if (floats <= g_cap_floats) return true;
    const uint64_t cap = floats + (floats >> 1) + 4096;

    if (g_fbuf_srv) g_fbuf_srv->Release();
    if (g_fbuf) g_fbuf->Release();
    if (g_fout_uav) g_fout_uav->Release();
    if (g_fout) g_fout->Release();
    if (g_fout8_uav) g_fout8_uav->Release();
    if (g_fout8) g_fout8->Release();
    if (g_staging) g_staging->Release();
    g_fbuf_srv = nullptr;
    g_fbuf = nullptr;
    g_fout = nullptr;
    g_fout8 = nullptr;
    g_staging = nullptr;
    g_fout_uav = nullptr;
    g_fout8_uav = nullptr;

    D3D11_BUFFER_DESC bd = {};
    /* StructuredBuffer<float>: buffers must carry STRUCTURED + stride 4 */
    bd.MiscFlags = D3D11_RESOURCE_MISC_BUFFER_STRUCTURED;
    bd.StructureByteStride = 4;
    bd.ByteWidth = (UINT)(cap * 4);
    bd.Usage = D3D11_USAGE_DYNAMIC;
    bd.BindFlags = D3D11_BIND_SHADER_RESOURCE;
    bd.CPUAccessFlags = D3D11_CPU_ACCESS_WRITE;
    if (FAILED(g_dev->CreateBuffer(&bd, nullptr, &g_fbuf))) return false;

    D3D11_SHADER_RESOURCE_VIEW_DESC sv = {};
    sv.Format = DXGI_FORMAT_UNKNOWN;
    sv.ViewDimension = D3D11_SRV_DIMENSION_BUFFER;
    sv.Buffer.FirstElement = 0;
    sv.Buffer.NumElements = (UINT)cap;
    if (FAILED(g_dev->CreateShaderResourceView(g_fbuf, &sv, &g_fbuf_srv))) return false;

    bd.Usage = D3D11_USAGE_DEFAULT;
    bd.CPUAccessFlags = 0;
    bd.BindFlags = D3D11_BIND_UNORDERED_ACCESS;
    if (FAILED(g_dev->CreateBuffer(&bd, nullptr, &g_fout))) return false;
    D3D11_UNORDERED_ACCESS_VIEW_DESC uv = {};
    uv.Format = DXGI_FORMAT_UNKNOWN;
    uv.ViewDimension = D3D11_UAV_DIMENSION_BUFFER;
    uv.Buffer.FirstElement = 0;
    uv.Buffer.NumElements = (UINT)cap;
    if (FAILED(g_dev->CreateUnorderedAccessView(g_fout, &uv, &g_fout_uav))) return false;

    if (FAILED(g_dev->CreateBuffer(&bd, nullptr, &g_fout8))) return false;
    if (FAILED(g_dev->CreateUnorderedAccessView(g_fout8, &uv, &g_fout8_uav))) return false;

    bd.Usage = D3D11_USAGE_STAGING;
    bd.BindFlags = 0;
    bd.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
    if (FAILED(g_dev->CreateBuffer(&bd, nullptr, &g_staging))) return false;

    g_cap_floats = cap;
    return true;
}

bool ensure_scratch(uint64_t bytes)
{
    if (g_scratch && bytes <= g_scratch_bytes) return true;
    clear_scratch_srvs();          /* views belong to the old buffer */
    if (g_scratch) g_scratch->Release();
    g_scratch = nullptr;
    D3D11_BUFFER_DESC bd = {};
    bd.ByteWidth = (UINT)(bytes + 65536);
    bd.Usage = D3D11_USAGE_DYNAMIC;
    bd.BindFlags = D3D11_BIND_SHADER_RESOURCE;
    bd.CPUAccessFlags = D3D11_CPU_ACCESS_WRITE;
    bd.MiscFlags = D3D11_RESOURCE_MISC_BUFFER_STRUCTURED;
    bd.StructureByteStride = 4;
    if (FAILED(g_dev->CreateBuffer(&bd, nullptr, &g_scratch))) return false;
    g_scratch_bytes = bd.ByteWidth;
    return true;
}

bool make_scratch_srv(uint64_t float_offset, uint64_t nfloats,
                      ID3D11ShaderResourceView** out)
{
    D3D11_SHADER_RESOURCE_VIEW_DESC sv = {};
    sv.Format = DXGI_FORMAT_UNKNOWN;
    sv.ViewDimension = D3D11_SRV_DIMENSION_BUFFER;
    sv.Buffer.FirstElement = (UINT)float_offset;
    sv.Buffer.NumElements = (UINT)nfloats;
    return SUCCEEDED(g_dev->CreateShaderResourceView(g_scratch, &sv, out));
}

/* upload frame + table slices, dispatch, read back.
 * blocks[] provide SRVs for ta..t? (up to 4, in order); map_block -> gmap;
 * cached LUT -> lut. Binding uses per-entry reflection slots. */
bool run_kernel(const ShaderInfo& si, const CB& cb,
                const float* in, uint64_t floats,
                const float* blocks[4], const uint64_t block_n[4], uint64_t nblocks,
                const float* map_block, uint64_t map_n,
                bool out_u8, void* out, uint64_t out_elems)
{
    if (!ensure_frame(floats)) return false;

    uint64_t scratch_floats = 0;
    uint64_t offs[4] = {0, 0, 0, 0};
    for (uint64_t i = 0; i < nblocks; ++i) {
        offs[i] = scratch_floats;
        scratch_floats += (block_n[i] + 3) & ~uint64_t(3);   /* 16 B align */
    }
    const uint64_t map_off = scratch_floats;
    if (map_block) scratch_floats += (map_n + 3) & ~uint64_t(3);

    if (scratch_floats > 0 && !ensure_scratch(scratch_floats * 4)) return false;

    {
        D3D11_MAPPED_SUBRESOURCE m;
        /* WRITE_DISCARD: plain WRITE on dynamic structured buffers is
         * rejected by some drivers (E_INVALIDARG) */
        if (FAILED(g_ctx->Map(g_fbuf, 0, D3D11_MAP_WRITE_DISCARD, 0, &m))) return false;
        memcpy(m.pData, in, (size_t)floats * 4);
        g_ctx->Unmap(g_fbuf, 0);
    }

    ID3D11ShaderResourceView* table_srv[4] = {nullptr, nullptr, nullptr, nullptr};
    bool srv_transient[4] = {false, false, false, false};
    ID3D11ShaderResourceView* map_srv = nullptr;
    bool map_transient = false;
    if (scratch_floats > 0) {
        D3D11_MAPPED_SUBRESOURCE m;
        if (FAILED(g_ctx->Map(g_scratch, 0, D3D11_MAP_WRITE_DISCARD, 0, &m))) return false;
        uint8_t* base = (uint8_t*)m.pData;
        for (uint64_t i = 0; i < nblocks; ++i)
            memcpy(base + offs[i] * 4, blocks[i], (size_t)block_n[i] * 4);
        if (map_block) memcpy(base + map_off * 4, map_block, (size_t)map_n * 4);
        g_ctx->Unmap(g_scratch, 0);
        for (uint64_t i = 0; i < nblocks; ++i) {
            table_srv[i] = get_scratch_srv(offs[i], block_n[i]);
            if (!table_srv[i]) {
                if (!make_scratch_srv(offs[i], block_n[i], &table_srv[i])) {
                    for (uint64_t j = 0; j < i; ++j)
                        if (srv_transient[j] && table_srv[j]) table_srv[j]->Release();
                    return false;
                }
                srv_transient[i] = true;   /* cache full: own this view */
            }
        }
        if (map_block) {
            map_srv = get_scratch_srv(map_off, map_n);
            if (!map_srv) {
                if (!make_scratch_srv(map_off, map_n, &map_srv)) {
                    for (uint64_t i = 0; i < nblocks; ++i)
                        if (srv_transient[i] && table_srv[i]) table_srv[i]->Release();
                    return false;
                }
                map_transient = true;
            }
        }
    }

    /* fixed slots: fin=t0 ta=t1 tb=t2 tc=t3 td=t4 lut=t5 gmap=t6 (see HLSL) */
    ID3D11ShaderResourceView* slots[SRV_COUNT] = {nullptr, nullptr, nullptr,
                                                  nullptr, nullptr, nullptr,
                                                  nullptr};
    slots[SRV_FIN] = g_fbuf_srv;
    slots[SRV_TA] = table_srv[0];
    slots[SRV_TB] = table_srv[1];
    slots[SRV_TC] = table_srv[2];
    slots[SRV_TD] = table_srv[3];
    slots[SRV_LUT] = g_lut_srv;
    slots[SRV_GMAP] = map_srv;

    {
        D3D11_MAPPED_SUBRESOURCE cm;
        if (SUCCEEDED(g_ctx->Map(g_k.cbuf, 0, D3D11_MAP_WRITE_DISCARD, 0, &cm))) {
            memcpy(cm.pData, &cb, sizeof(CB));
            g_ctx->Unmap(g_k.cbuf, 0);
        }
    }
    g_ctx->CSSetShader(si.cs, nullptr, 0);
    g_ctx->CSSetConstantBuffers(0, 1, &g_k.cbuf);
    g_ctx->CSSetShaderResources(0, SRV_COUNT, slots);

    ID3D11UnorderedAccessView* uav_slots[2] = {nullptr, nullptr};
    /* fout = u0, fout8 = u1 */
    uav_slots[out_u8 ? 1 : 0] = out_u8 ? g_fout8_uav : g_fout_uav;
    g_ctx->CSSetUnorderedAccessViews(0, 2, uav_slots, nullptr);

    g_ctx->Dispatch((UINT)((floats + 63) / 64), 1, 1);

    ID3D11Buffer* src = out_u8 ? g_fout8 : g_fout;
    /* partial readback: copy only the produced bytes, not the whole
     * capacity-scaled staging buffer (less PCIe/memory traffic, same data) */
    {
        D3D11_BOX box = {};
        box.left = 0; box.top = 0; box.front = 0;
        box.right = (UINT)(out_elems * 4); box.bottom = 1; box.back = 1;
        g_ctx->CopySubresourceRegion(g_staging, 0, 0, 0, 0, src, 0, &box);
    }

    ID3D11ShaderResourceView* none[SRV_COUNT] = {nullptr, nullptr, nullptr,
                                                 nullptr, nullptr, nullptr,
                                                 nullptr};
    g_ctx->CSSetShaderResources(0, SRV_COUNT, none);
    ID3D11UnorderedAccessView* noneu[2] = {nullptr, nullptr};
    g_ctx->CSSetUnorderedAccessViews(0, 2, noneu, nullptr);

    for (uint64_t i = 0; i < 4; ++i)
        if (srv_transient[i] && table_srv[i]) table_srv[i]->Release();
    if (map_transient && map_srv) map_srv->Release();

    D3D11_MAPPED_SUBRESOURCE rm;
    if (FAILED(g_ctx->Map(g_staging, 0, D3D11_MAP_READ, 0, &rm))) return false;
    if (out_u8) {
        const uint32_t* u = (const uint32_t*)rm.pData;
        uint8_t* d = (uint8_t*)out;
        for (uint64_t i = 0; i < out_elems; ++i) d[i] = (uint8_t)(u[i] & 0xFFu);
    } else {
        memcpy(out, rm.pData, (size_t)out_elems * 4);
    }
    g_ctx->Unmap(g_staging, 0);
    return true;
}

/* float32 slope table matching the CPU InterpTables::init exactly */
void fill_slopes(const float* xp, const float* fp, int64_t n, float* dst)
{
    for (int64_t i = 0; i + 1 < n; ++i)
        dst[i] = (float)((fp[i + 1] - fp[i]) / (xp[i + 1] - xp[i]));
    if (n > 0) dst[n - 1] = 0.0f;
}

} /* anonymous namespace */

/* =============================================================== exports */

SP_API int sp_gpu_probe(void)
{
    std::lock_guard<std::mutex> lk(g_mu);
    return build_shaders() ? 1 : 0;
}

SP_API int sp_gpu_is_warp(void)
{
    std::lock_guard<std::mutex> lk(g_mu);
    return (g_dev && g_warp) ? 1 : 0;
}

SP_API void sp_gpu_release(void)
{
    std::lock_guard<std::mutex> lk(g_mu);
    release_all();
}

SP_API int sp_gpu_lut_apply(const void* in, int64_t n, const void* lut, int lut_size,
                            void* out)
{
    std::lock_guard<std::mutex> lk(g_mu);
    if (!build_shaders()) return 0;

    const uint64_t fl = (uint64_t)(lut_size + 1) * (lut_size + 1) * (lut_size + 1) * 3;
    if (lut != g_lut_key || lut_size != g_lut_size || !g_lut_srv) {
        if (g_lut_srv) g_lut_srv->Release();
        if (g_lut_buf) g_lut_buf->Release();
        g_lut_srv = nullptr;
        g_lut_buf = nullptr;
        D3D11_BUFFER_DESC bd = {};
        bd.ByteWidth = (UINT)(fl * 4);
        bd.Usage = D3D11_USAGE_IMMUTABLE;
        bd.BindFlags = D3D11_BIND_SHADER_RESOURCE;
        bd.MiscFlags = D3D11_RESOURCE_MISC_BUFFER_STRUCTURED;
        bd.StructureByteStride = 4;
        D3D11_SUBRESOURCE_DATA sd = {lut, (UINT)(fl * 4), 0};
        if (FAILED(g_dev->CreateBuffer(&bd, &sd, &g_lut_buf))) return 0;
        D3D11_SHADER_RESOURCE_VIEW_DESC sv = {};
        sv.Format = DXGI_FORMAT_UNKNOWN;
        sv.ViewDimension = D3D11_SRV_DIMENSION_BUFFER;
        sv.Buffer.NumElements = (UINT)fl;
        if (FAILED(g_dev->CreateShaderResourceView(g_lut_buf, &sv, &g_lut_srv))) return 0;
        g_lut_key = lut;
        g_lut_size = lut_size;
    }

    CB cb = {};
    cb.total = (uint32_t)(n * 3);
    cb.a0 = (uint32_t)lut_size;
    const float* blocks[4] = {nullptr, nullptr, nullptr, nullptr};
    const uint64_t block_n[4] = {0, 0, 0, 0};
    return run_kernel(g_k.lut, cb, (const float*)in, (uint64_t)n * 3,
                      blocks, block_n, 0, nullptr, 0, false, out,
                      (uint64_t)n * 3) ? 1 : 0;
}

SP_API void sp_gpu_lut_forget(void)
{
    std::lock_guard<std::mutex> lk(g_mu);
    if (g_lut_srv) { g_lut_srv->Release(); g_lut_srv = nullptr; }
    if (g_lut_buf) { g_lut_buf->Release(); g_lut_buf = nullptr; }
    g_lut_key = nullptr;
    g_lut_size = 0;
}

SP_API int sp_gpu_pq_apply(const void* in, int64_t n, int mode,
                           const float* nits, int64_t n_nits,
                           const float* mono,
                           const float* vr, const float* vg, const float* vb,
                           void* out)
{
    std::lock_guard<std::mutex> lk(g_mu);
    if (!build_shaders()) return 0;
    static std::vector<float> packed, slopes;   /* serialized by g_mu */
    const float* blocks[4] = {nits, nullptr, nullptr, nullptr};
    uint64_t block_n[4] = {(uint64_t)n_nits, 0, 0, 0};
    if (mode == 0) {
        blocks[1] = mono;
        block_n[1] = (uint64_t)n_nits;
        slopes.resize((size_t)n_nits);
        fill_slopes(nits, mono, n_nits, slopes.data());
    } else {
        packed.resize((size_t)n_nits * 3);
        slopes.resize((size_t)n_nits * 3);
        memcpy(&packed[0], vb, (size_t)n_nits * 4);          /* ch0 = B */
        memcpy(&packed[n_nits], vg, (size_t)n_nits * 4);     /* ch1 = G */
        memcpy(&packed[2 * n_nits], vr, (size_t)n_nits * 4); /* ch2 = R */
        fill_slopes(nits, vb, n_nits, &slopes[0]);
        fill_slopes(nits, vg, n_nits, &slopes[n_nits]);
        fill_slopes(nits, vr, n_nits, &slopes[2 * n_nits]);
        blocks[1] = packed.data();
        block_n[1] = (uint64_t)n_nits * 3;
    }
    blocks[2] = slopes.data();
    block_n[2] = slopes.size();
    CB cb = {};
    cb.total = (uint32_t)(n * 3);
    cb.a0 = (uint32_t)n_nits;
    cb.a1 = (uint32_t)(mode == 0 ? 0 : 1);
    return run_kernel(g_k.pq, cb, (const float*)in, (uint64_t)n * 3,
                      blocks, block_n, 3, nullptr, 0, false, out,
                      (uint64_t)n * 3) ? 1 : 0;
}

SP_API int sp_gpu_tonemap_clip_gamma(const void* in, int64_t n, double clip_nits,
                                     double gamma, int gamma_enabled, void* out)
{
    std::lock_guard<std::mutex> lk(g_mu);
    if (!build_shaders()) return 0;
    CB cb = {};
    cb.total = (uint32_t)(n * 3);
    cb.a0 = (uint32_t)(gamma_enabled ? 1 : 0);
    cb.f0 = (float)clip_nits;
    cb.f1 = (float)(1.0 / gamma);
    const float* blocks[4] = {nullptr, nullptr, nullptr, nullptr};
    const uint64_t block_n[4] = {0, 0, 0, 0};
    return run_kernel(g_k.clip, cb, (const float*)in, (uint64_t)n * 3,
                      blocks, block_n, 0, nullptr, 0, false, out,
                      (uint64_t)n * 3) ? 1 : 0;
}

SP_API int sp_gpu_gamma_pow(const void* in, int64_t n, double gamma, void* out)
{
    std::lock_guard<std::mutex> lk(g_mu);
    if (!build_shaders()) return 0;
    CB cb = {};
    cb.total = (uint32_t)(n * 3);
    cb.f0 = (float)(1.0 / gamma);
    const float* blocks[4] = {nullptr, nullptr, nullptr, nullptr};
    const uint64_t block_n[4] = {0, 0, 0, 0};
    return run_kernel(g_k.gamma, cb, (const float*)in, (uint64_t)n * 3,
                      blocks, block_n, 0, nullptr, 0, false, out,
                      (uint64_t)n * 3) ? 1 : 0;
}

SP_API int sp_gpu_custom_gamma(const void* in, int64_t n, int mode,
                               const float* mono,
                               const float* vr, const float* vg, const float* vb,
                               void* out)
{
    std::lock_guard<std::mutex> lk(g_mu);
    if (!build_shaders()) return 0;
    const int64_t NP = 64;
    static std::vector<float> xp(NP), fp(64 * 3), slopes(192);   /* g_mu */
    const double step = 1.0 / 63.0;   /* identical to the CPU linspace */
    for (int64_t i = 0; i < NP; ++i)
        xp[i] = (i == 0) ? 0.0f : (i == NP - 1) ? 1.0f : (float)(step * (double)i);
    auto prep = [&](const float* c, float* d) {
        for (int64_t i = 0; i < NP; ++i) d[i] = (float)(c[i] / 255.0f);
    };
    if (mode == 0) {
        prep(mono, fp.data());
    } else {
        prep(vb, fp.data());
        prep(vg, fp.data() + 64);
        prep(vr, fp.data() + 128);
    }
    if (mode == 0) {
        fill_slopes(xp.data(), fp.data(), 64, slopes.data());
    } else {
        fill_slopes(xp.data(), fp.data(), 64, &slopes[0]);
        fill_slopes(xp.data(), fp.data() + 64, 64, &slopes[64]);
        fill_slopes(xp.data(), fp.data() + 128, 64, &slopes[128]);
    }
    const float* blocks[4] = {xp.data(), fp.data(), slopes.data(), nullptr};
    const uint64_t block_n[4] = {64, mode == 0 ? 64u : 192u,
                                 mode == 0 ? 64u : 192u, 0};
    CB cb = {};
    cb.total = (uint32_t)(n * 3);
    cb.a0 = (uint32_t)(mode == 0 ? 0 : 1);
    return run_kernel(g_k.custom, cb, (const float*)in, (uint64_t)n * 3,
                      blocks, block_n, 3, nullptr, 0, false, out,
                      (uint64_t)n * 3) ? 1 : 0;
}

SP_API int sp_gpu_saturation(const void* in, int64_t n, double strength, void* out)
{
    std::lock_guard<std::mutex> lk(g_mu);
    if (!build_shaders()) return 0;
    CB cb = {};
    cb.total = (uint32_t)(n * 3);
    cb.f0 = (float)strength;
    const float* blocks[4] = {nullptr, nullptr, nullptr, nullptr};
    const uint64_t block_n[4] = {0, 0, 0, 0};
    return run_kernel(g_k.sat, cb, (const float*)in, (uint64_t)n * 3,
                      blocks, block_n, 0, nullptr, 0, false, out,
                      (uint64_t)n * 3) ? 1 : 0;
}

SP_API int sp_gpu_mul_clip(const void* in, int64_t n, double factor, void* out)
{
    std::lock_guard<std::mutex> lk(g_mu);
    if (!build_shaders()) return 0;
    CB cb = {};
    cb.total = (uint32_t)(n * 3);
    cb.f0 = (float)factor;
    const float* blocks[4] = {nullptr, nullptr, nullptr, nullptr};
    const uint64_t block_n[4] = {0, 0, 0, 0};
    return run_kernel(g_k.mulclip, cb, (const float*)in, (uint64_t)n * 3,
                      blocks, block_n, 0, nullptr, 0, false, out,
                      (uint64_t)n * 3) ? 1 : 0;
}

SP_API int sp_gpu_mul_map_clip(const void* in, int64_t n, const float* map, void* out)
{
    std::lock_guard<std::mutex> lk(g_mu);
    if (!build_shaders()) return 0;
    CB cb = {};
    cb.total = (uint32_t)(n * 3);
    const float* blocks[4] = {nullptr, nullptr, nullptr, nullptr};
    const uint64_t block_n[4] = {0, 0, 0, 0};
    return run_kernel(g_k.mulmap, cb, (const float*)in, (uint64_t)n * 3,
                      blocks, block_n, 0, map, (uint64_t)n, false, out,
                      (uint64_t)n * 3) ? 1 : 0;
}

SP_API int sp_gpu_to_u8(const void* in, int64_t n, void* out)
{
    std::lock_guard<std::mutex> lk(g_mu);
    if (!build_shaders()) return 0;
    CB cb = {};
    cb.total = (uint32_t)(n * 3);
    const float* blocks[4] = {nullptr, nullptr, nullptr, nullptr};
    const uint64_t block_n[4] = {0, 0, 0, 0};
    return run_kernel(g_k.u8, cb, (const float*)in, (uint64_t)n * 3,
                      blocks, block_n, 0, nullptr, 0, true, out,
                      (uint64_t)n * 3) ? 1 : 0;
}

SP_API int sp_gpu_ambilight(const void* in, int h, int w,
                            double percent, double power, void* out)
{
    std::lock_guard<std::mutex> lk(g_mu);
    if (!build_shaders()) return 0;
    if (percent <= 0) {
        memcpy(out, in, (size_t)h * w * 3 * sizeof(float));
        return 1;
    }
    /* no CPU-side copy of the frame here: ambiMain writes EVERY element
     * (interior pixels are copied fin -> fout on the GPU), so the old
     * memcpy(out, in) was dead work. On dispatch failure the bridge falls
     * back to the CPU path, which writes the full output too. */

    int dx = (int)((double)w * percent);
    int dy = (int)((double)h * percent);
    if (dx < 1) dx = 1;
    if (dy < 1) dy = 1;

    /* serialized by g_mu: static scratch, no per-frame allocations */
    static std::vector<float> top, bot, left, right, ytop, ybot, xleft, xright, colors;
    top.resize((size_t)w * 3); bot.resize((size_t)w * 3);
    left.resize((size_t)h * 3); right.resize((size_t)h * 3);
    spx_ambilight_edges((const float*)in, h, w, dx, dy,
                        top.data(), bot.data(), left.data(), right.data());
    ytop.resize(h); ybot.resize(h); xleft.resize(w); xright.resize(w);
    spx_ambilight_weights(h, w, dx, dy, power,
                          ytop.data(), ybot.data(), xleft.data(), xright.data());

    colors.resize(((size_t)w * 3) * 2 + ((size_t)h * 3) * 2);
    memcpy(colors.data(), top.data(), (size_t)w * 3 * 4);
    memcpy(colors.data() + (size_t)w * 3, bot.data(), (size_t)w * 3 * 4);
    memcpy(colors.data() + 2 * (size_t)w * 3, left.data(), (size_t)h * 3 * 4);
    memcpy(colors.data() + 2 * (size_t)w * 3 + (size_t)h * 3, right.data(),
           (size_t)h * 3 * 4);

    CB cb = {};
    cb.total = (uint32_t)(h * w * 3);
    cb.a0 = (uint32_t)h;
    cb.a1 = (uint32_t)w;
    cb.a2 = (uint32_t)dx;
    cb.f0 = (float)dy;
    const float* blocks[4] = {ytop.data(), ybot.data(), xleft.data(), xright.data()};
    const uint64_t block_n[4] = {(uint64_t)h, (uint64_t)h, (uint64_t)w, (uint64_t)w};
    return run_kernel(g_k.ambi, cb, (const float*)in, (uint64_t)h * w * 3,
                      blocks, block_n, 4, colors.data(),
                      (uint64_t)colors.size(), false, out,
                      (uint64_t)h * w * 3) ? 1 : 0;
}
