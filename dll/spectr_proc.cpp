/*
 * spectr_proc.dll - native CPU processing/compute library for Spectr-aLED
 * (ABI v2: the whole frame pipeline is capped at float32 - no float64
 * promotion anywhere in frame math; see dll/PROC_DLL.md)
 *
 * Bit-exact port of the per-frame numpy pipeline (image/processing.py,
 * image/image_processor.py, image/cache_optimizer.py "optimized" path,
 * power/power_manager.py sums) to C++/SSE scalar float32. The GPU backend
 * (D3D11 compute, spectr_proc_gpu.cpp in this same DLL) executes the same
 * float32 formulas, so CPU and GPU agree bit-for-bit on everything except
 * the transcendental pow stage (documented ULP tolerance).
 *
 * Exactness rules verified against numpy 1.24.3 (see _probe/numpy_semantics_probe*.py):
 *   - elementwise float32 ops round per-operation in float32 (compile /fp:strict,
 *     no FMA contraction), matching numpy's per-ufunc loops;
 *   - python float scalars are cast to float32 BEFORE the op (NEP50
 *     weak-scalar semantics); the result stays float32;
 *   - np.power on float32 uses CRT powf with the exponent rounded to float32
 *     (verified equal to the ucrtbase powf this DLL links against);
 *   - the fp32-cap interp kernel (PQ / custom gamma) evaluates in float32:
 *       slope = (dy[i+1] - dy[i]) / (dx[i+1] - dx[i])     [f32]
 *       y     = slope * (x - dx[i]) + dy[i]               [f32, mul then add]
 *     x < dx[0] -> dy[0]; x >= dx[size-1] (or NaN) -> dy[size-1]
 *     (same segment semantics as numpy's compiled_interp, fp32 precision);
 *   - LUT trilinear: pos = v * S (f32); f = pos - floor(pos) in FLOAT32 (the
 *     fp32 cap removes numpy's accidental float64 promotion); blend order and
 *     float32 rounding identical to the CPU fallback and the GPU kernel;
 *   - np.percentile(90, linear): virtual index 0.9*(n-1) in double (scalar),
 *     per-element in float32 with d = b - a (f32):
 *       t < 0.5 ? a + d*(float)t : b - d*(float)(1.0 - t)
 *     edge region means are plain sequential float32 sums / n;
 *   - weight sums group exactly as numpy's left-assoc expression:
 *     ((top + bot) + left) + right (both for sum_w and for the final blend);
 *   - numpy's astype(uint8): truncate toward zero, wrap mod 256; NaN -> 0;
 *   - flat np.sum/np.mean float32 reductions are CPU-SIMD-pairwise-dependent:
 *     avg/peak nits and LED power sums accumulate in double instead
 *     (display-only scalars; never float64 for pixel data - see docs).
 *
 * CPU only for these exports; the GPU exports live in spectr_proc_gpu.cpp.
 * Thread-safe: every entry point is stateless except sp_set_threads and the
 * GPU device context (serialized internally).
 *
 * Build (VS dev prompt): build_proc_dll.bat   (cl /LD /O2 /fp:strict)
 */

#include <cmath>
#include <cstdint>
#include <cstring>
#include <thread>
#include <vector>
#include <algorithm>
#include <atomic>
#include <condition_variable>
#include <memory>
#include <mutex>
#include <emmintrin.h>

#include "spectr_proc_internal.h"

#define SP_API extern "C" __declspec(dllexport)

#define SP_VERSION 2

namespace {

/* ---------------------------------------------------------------- helpers */

inline float clipf(float v, float lo, float hi)
{
    /* numpy.clip: NaN passes through (comparisons false) */
    if (v < lo) return lo;
    if (v > hi) return hi;
    return v;
}

/* fp32 interp kernel tables (PQ nits/curves and custom gamma are all f32).
 * eval() locates the segment with a branchless SIMD count instead of the old
 * branch-misprediction-prone binary search: for a strictly monotone table the
 * binary search yields the unique i with xp[i] <= x < xp[i+1], which is
 * exactly (# of k with xp[k] <= x) - 1. Same float comparisons, same
 * segment, bit-identical result - roughly 3x faster per element. */
struct InterpTables {
    std::vector<float> xp, fp, slope;
    std::vector<float> xp_pad;      /* xp padded with +inf to 4-float chunks */
    int nchunks = 0;
    int64_t n = 0;

    void init(const float* xp32, const float* fp32, int64_t nn)
    {
        n = nn;
        xp.resize(nn);
        fp.resize(nn);
        slope.resize(nn > 0 ? nn - 1 : 0);
        for (int64_t i = 0; i < nn; ++i) {
            xp[i] = xp32[i];
            fp[i] = fp32[i];
        }
        for (int64_t i = 0; i + 1 < nn; ++i) {
            slope[i] = (float)((fp[i + 1] - fp[i]) / (xp[i + 1] - xp[i]));
        }
        xp_pad.assign(((size_t)((nn + 3) & ~int64_t(3))), INFINITY);
        for (int64_t i = 0; i < nn; ++i) xp_pad[i] = xp[i];
        nchunks = (int)((nn + 3) >> 2);
    }

    float eval(float x) const
    {
        if (x < xp[0]) return fp[0];
        if (std::isnan(x)) return fp[n - 1];
        if (x >= xp[n - 1]) return fp[n - 1];
        /* i = #{k : xp[k] <= x} - 1, counted in 4-wide chunks; the +inf
         * padding never satisfies xp[k] <= x for x < xp[n-1] (checked above) */
        const __m128 xv = _mm_set1_ps(x);
        __m128i cnt = _mm_setzero_si128();
        const float* p = xp_pad.data();
        for (int c = 0; c < nchunks; ++c) {
            const __m128 m = _mm_cmple_ps(_mm_loadu_ps(p + c * 4), xv);
            cnt = _mm_sub_epi32(cnt, _mm_castps_si128(m));
        }
        __m128i sh = _mm_shuffle_epi32(cnt, _MM_SHUFFLE(2, 3, 0, 1));
        cnt = _mm_add_epi32(cnt, sh);
        sh = _mm_shuffle_epi32(cnt, _MM_SHUFFLE(1, 0, 3, 2));
        cnt = _mm_add_epi32(cnt, sh);
        const int i = _mm_cvtsi128_si32(cnt) - 1;
        return (float)(float(slope[i] * (x - xp[i])) + fp[i]);
    }
};

/* np.linspace(0.0, 1.0, n) values as float32 (numpy computes step*i in
 * double and casts once; endpoints exact) */
inline double linspace_step(int64_t n) { return 1.0 / (double)(n - 1); }

inline float linspace_f32(int64_t i, int64_t n, double step)
{
    if (i == 0) return 0.0f;
    if (i == n - 1) return 1.0f;
    return (float)(step * (double)i);
}

/* np.percentile(x, 90, linear) fp32 kernel over n SORTED float32 values */
inline float percentile90_sorted(const float* sv, int64_t n)
{
    const double idx = 0.9 * (double)(n - 1);
    const int64_t i0 = (int64_t)std::floor(idx);
    const double t = idx - (double)i0;
    const int64_t i1 = (i0 + 1 < n) ? i0 + 1 : i0;
    const float a = sv[i0];
    const float b = sv[i1];
    const float d = (float)(b - a);
    if (t < 0.5) return (float)(a + (float)(d * (float)t));
    return (float)(b - (float)(d * (float)(1.0 - t)));
}

/* numpy's astype(uint8): truncate toward zero, wrap mod 256; NaN -> 0 */
inline uint8_t to_u8(float v)
{
    if (std::isnan(v)) return 0;
    float t = std::trunc(v);
    if (t <= 0.0f) {
        if (t > -256.0f) return 0;
        const double m = std::fmod((double)t, 256.0);
        return (uint8_t)(int32_t)(m < 0.0 ? m + 256.0 : m);
    }
    return (uint8_t)(uint32_t)t;   /* (uint) truncs toward zero, then wrap */
}

int g_num_threads = (int)std::thread::hardware_concurrency();

/* Persistent worker pool (latency: no thread spawn per parallel region).
 * The split is identical to the old spawn-per-call version: chunk =
 * ceil(n/nt), worker k computes [chunk*k, min(n, chunk*(k+1))) - every
 * element is still processed by exactly one fn(begin,end) range, so results
 * are bit-identical; only the per-call spawn/join cost disappears. The pool
 * is a leaked singleton with detached workers, so it is unload-safe. */
struct SpJob {
    void (*run)(void*, int64_t, int64_t);
    void* ctx;
    int64_t n, chunk;
    std::atomic<int64_t> next;
    std::atomic<int> done;
};

class SpPool {
public:
    void run(void (*fn)(void*, int64_t, int64_t), void* ctx, int64_t n, int nt)
    {
        const int64_t chunk = (n + nt - 1) / nt;
        const int nchunks = (int)((n + chunk - 1) / chunk);

        std::unique_lock<std::mutex> lk(m_);
        while (live_ < nt - 1) {
            workers_.emplace_back([this] { worker_loop(); });
            workers_.back().detach();
            ++live_;
        }
        auto j = std::make_shared<SpJob>();
        j->run = fn;
        j->ctx = ctx;
        j->n = n;
        j->chunk = chunk;
        j->next.store(0);
        j->done.store(0);
        job_ = j;
        ++epoch_;
        cv_.notify_all();
        lk.unlock();

        claim(j.get());
        std::unique_lock<std::mutex> lk2(m_);
        done_cv_.wait(lk2, [&] { return j->done.load() >= nchunks; });
    }

private:
    static void claim(SpJob* j)
    {
        for (;;) {
            const int64_t a = j->next.fetch_add(j->chunk);
            if (a >= j->n) break;
            const int64_t b = (a + j->chunk < j->n) ? a + j->chunk : j->n;
            j->run(j->ctx, a, b);
            j->done.fetch_add(1);
        }
    }

    void worker_loop()
    {
        uint64_t seen = 0;
        for (;;) {
            std::shared_ptr<SpJob> j;
            {
                std::unique_lock<std::mutex> lk(m_);
                cv_.wait(lk, [&] { return epoch_ != seen; });
                seen = epoch_;
                j = job_;
            }
            SpJob* jj = j.get();
            for (;;) {
                const int64_t a = jj->next.fetch_add(jj->chunk);
                if (a >= jj->n) break;
                const int64_t b = (a + jj->chunk < jj->n) ? a + jj->chunk : jj->n;
                jj->run(jj->ctx, a, b);
                jj->done.fetch_add(1);
            }
            j.reset();
            /* lock edge: pairs with the predicate check under m_ in run(),
             * so a done-count update can never be missed by the waiter */
            { std::lock_guard<std::mutex> lk(m_); }
            done_cv_.notify_all();
        }
    }

    std::mutex m_;
    std::condition_variable cv_, done_cv_;
    std::shared_ptr<SpJob> job_;
    uint64_t epoch_ = 0;
    int live_ = 0;
    std::vector<std::thread> workers_;
};

SpPool* pool()
{
    static SpPool* p = new SpPool();   /* leaked on purpose (unload-safe) */
    return p;
}

/* Threading pays off only for big element counts (LUT work); per-frame
 * 120x68 pixel ops run serially - dispatch would cost more than the op. */
template <typename Fn>
void parallel_for(int64_t n, int64_t threshold, Fn fn)
{
    const int nt = (g_num_threads > 1) ? g_num_threads : 1;
    if (nt <= 1 || n < threshold) {
        fn(0, n);
        return;
    }
    struct Ctx { Fn* fn; } ctx{ &fn };
    pool()->run([](void* c, int64_t a, int64_t b) {
        (*(Ctx*)c).fn->operator()(a, b);
    }, &ctx, n, nt);
}

/* -------------------------------------------------------------- LUT apply */

/* fp32 trilinear - same formula/order as the numpy fallback and the GPU
 * kernel: pos = v * S; fr = pos - floor(pos) (float32); corners indexed on
 * the (S+1)^3 grid; blend mul-then-add in float32.
 * Cache optimization: the 8 corner cells (3 floats each) are loaded once per
 * pixel and reused for all 3 output channels (previously each channel
 * re-derived the 8 addresses), and the corner lines of pixel p+32 are
 * prefetched to hide L2/L3 latency of the random 3D-LUT lookups.
 * Values, indices and the blend order are unchanged -> bit-identical. */
void lut_apply_impl(const float* in, int64_t n, const float* lut, int lut_size, float* out)
{
    const int SM1 = lut_size;
    const int64_t S = (int64_t)lut_size + 1;
    const int64_t PFD = 32;
    parallel_for(n, 65536, [&](int64_t a, int64_t b) {
        for (int64_t p = a; p < b; ++p) {
            int idx0[3], idx1[3];
            float fx[3];
            for (int c = 0; c < 3; ++c) {
                const float pos = (float)(in[p * 3 + c] * (float)SM1);
                const float i0f = std::floor(pos);
                int i0 = (int)i0f;
                if (i0 < 0) i0 = 0;
                if (i0 > SM1) i0 = SM1;
                int i1 = i0 + 1;
                if (i1 > SM1) i1 = SM1;
                idx0[c] = i0;
                idx1[c] = i1;
                fx[c] = (float)(pos - i0f);
            }

            if (p + PFD < b) {
                /* same index math for the lookahead pixel, prefetch corners */
                int q0[3], q1[3];
                for (int c = 0; c < 3; ++c) {
                    const float pos = (float)(in[(p + PFD) * 3 + c] * (float)SM1);
                    const float i0f = std::floor(pos);
                    int i0 = (int)i0f;
                    if (i0 < 0) i0 = 0;
                    if (i0 > SM1) i0 = SM1;
                    int i1 = i0 + 1;
                    if (i1 > SM1) i1 = SM1;
                    q0[c] = i0;
                    q1[c] = i1;
                }
                const char* qp = (const char*)lut;
#define SP_PF(ix, iy, iz) _mm_prefetch(qp + ((((int64_t)(ix) * S + (iy)) * S + (iz)) * 3) * 4, _MM_HINT_T0)
                SP_PF(q0[0], q0[1], q0[2]); SP_PF(q1[0], q0[1], q0[2]);
                SP_PF(q0[0], q1[1], q0[2]); SP_PF(q1[0], q1[1], q0[2]);
                SP_PF(q0[0], q0[1], q1[2]); SP_PF(q1[0], q0[1], q1[2]);
                SP_PF(q0[0], q1[1], q1[2]); SP_PF(q1[0], q1[1], q1[2]);
#undef SP_PF
            }

            const float x = fx[0], y = fx[1], z = fx[2];
            const float one_x = (float)(1.0f - x);
            const float one_y = (float)(1.0f - y);
            const float one_z = (float)(1.0f - z);
#define SP_LUTP(ix, iy, iz) (lut + ((((int64_t)(ix) * S + (iy)) * S + (iz)) * 3))
            const float* k000 = SP_LUTP(idx0[0], idx0[1], idx0[2]);
            const float* k100 = SP_LUTP(idx1[0], idx0[1], idx0[2]);
            const float* k010 = SP_LUTP(idx0[0], idx1[1], idx0[2]);
            const float* k110 = SP_LUTP(idx1[0], idx1[1], idx0[2]);
            const float* k001 = SP_LUTP(idx0[0], idx0[1], idx1[2]);
            const float* k101 = SP_LUTP(idx1[0], idx0[1], idx1[2]);
            const float* k011 = SP_LUTP(idx0[0], idx1[1], idx1[2]);
            const float* k111 = SP_LUTP(idx1[0], idx1[1], idx1[2]);
#undef SP_LUTP
            for (int c = 0; c < 3; ++c) {
                const float c000 = k000[c];
                const float c100 = k100[c];
                const float c010 = k010[c];
                const float c110 = k110[c];
                const float c001 = k001[c];
                const float c101 = k101[c];
                const float c011 = k011[c];
                const float c111 = k111[c];
                const float c00 = (float)((float)(c000 * one_x) + (float)(c100 * x));
                const float c01 = (float)((float)(c001 * one_x) + (float)(c101 * x));
                const float c10 = (float)((float)(c010 * one_x) + (float)(c110 * x));
                const float c11 = (float)((float)(c011 * one_x) + (float)(c111 * x));
                const float c0 = (float)((float)(c00 * one_y) + (float)(c10 * y));
                const float c1 = (float)((float)(c01 * one_y) + (float)(c11 * y));
                out[p * 3 + c] = (float)((float)(c0 * one_z) + (float)(c1 * z));
            }
        }
    });
}

/* ------------------------------------------------------------- LUT create */

/* Exact port of cache_optimizer.create_3d_lut_optimized (float32 per-op). */
void generate_lut_impl(const float* cal, int size, float* out)
{
    float white[3], red[3], green[3], blue[3], yellow[3], cyan[3], magenta[3];
    for (int c = 0; c < 3; ++c) {
        white[c] = cal[0 * 3 + c];
        red[c] = (float)((float)cal[1 * 3 + c] - 1.0f);
        green[c] = (float)((float)cal[2 * 3 + c] - 1.0f);
        blue[c] = (float)((float)cal[3 * 3 + c] - 1.0f);
        yellow[c] = (float)((float)cal[4 * 3 + c] - 1.0f);
        cyan[c] = (float)((float)cal[5 * 3 + c] - 1.0f);
        magenta[c] = (float)((float)cal[6 * 3 + c] - 1.0f);
    }

    const int S = size;
    const double step = linspace_step(S);

    parallel_for((int64_t)S * S * S, 262144, [&](int64_t a, int64_t b) {
        for (int64_t e = a; e < b; ++e) {
            const int i = (int)(e / ((int64_t)S * S));
            const int j = (int)((e / S) % S);
            const int k = (int)(e % S);

            const float c0 = (float)(linspace_f32(i, S, step) * white[0]);
            const float c1 = (float)(linspace_f32(j, S, step) * white[1]);
            const float c2 = (float)(linspace_f32(k, S, step) * white[2]);

            const float luma = (float)((float)((float)(c0 * 0.2126f) + (float)(c1 * 0.7152f)) + (float)(c2 * 0.0722f));
            const float bboost = clipf((float)(0.25f + (float)(0.75f * luma)), 0.25f, 1.0f);

            const float maxc = std::max(c0, std::max(c1, c2));
            const float minc = std::min(c0, std::min(c1, c2));

            float chroma = (float)(maxc - minc);
            chroma = (float)(chroma / (float)(maxc + 1e-5f));
            chroma = powf(chroma, (float)0.7);
            const float weight = (float)(chroma * bboost);

            float red_w = clipf((float)(c0 - std::max(c1, c2)), 0.0f, 1.0f);
            float green_w = clipf((float)(c1 - std::max(c0, c2)), 0.0f, 1.0f);
            float blue_w = clipf((float)(c2 - std::max(c0, c1)), 0.0f, 1.0f);
            float yellow_w = clipf((float)(std::min(c0, c1) - c2), 0.0f, 1.0f);
            float cyan_w = clipf((float)(std::min(c1, c2) - c0), 0.0f, 1.0f);
            float magenta_w = clipf((float)(std::min(c0, c2) - c1), 0.0f, 1.0f);

            red_w = (float)(powf(red_w, (float)1.4) * weight);
            green_w = (float)(powf(green_w, (float)1.4) * weight);
            blue_w = (float)(powf(blue_w, (float)1.4) * weight);
            yellow_w = (float)(powf(yellow_w, (float)1.3) * weight);
            cyan_w = (float)(powf(cyan_w, (float)1.3) * weight);
            magenta_w = (float)(powf(magenta_w, (float)1.3) * weight);

            for (int c = 0; c < 3; ++c) {
                const float base = (c == 0) ? c0 : (c == 1) ? c1 : c2;
                float fac = (float)(1.0f + (float)(red_w * red[c]));
                fac = (float)(fac + (float)(green_w * green[c]));
                fac = (float)(fac + (float)(blue_w * blue[c]));
                fac = (float)(fac + (float)(yellow_w * yellow[c]));
                fac = (float)(fac + (float)(cyan_w * cyan[c]));
                fac = (float)(fac + (float)(magenta_w * magenta[c]));
                out[e * 3 + c] = clipf((float)(base * fac), 0.0f, 1.0f);
            }
        }
    });
}

/* ------------------------------------------------------------- ambilight */

/* Exact port of cache_optimizer.apply_ambilight_optimized, fp32-capped.
 * Edge colors and weights are the shared spx_* helpers (also used by the
 * GPU backend) so both backends produce bit-identical ambilight output.
 * Weight sums and the final blend group EXACTLY like numpy's left-assoc
 * expressions: ((top + bot) + left) + right. */

} /* anonymous namespace */

/* shared scalar code for both backends (spectr_proc_internal.h) */
void spx_ambilight_edges(const float* in, int h, int w, int dx, int dy,
                         float* top, float* bot, float* left, float* right)
{
    /* Cache-blocked column scan: the old per-column stride-w*3 walk missed
     * cache on every element. Here each 64-column band is copied into a
     * small transposed buffer with fully SEQUENTIAL row reads, then the
     * per-column mean/sort/percentile run out of L1. The per-column value
     * order (k = 0..dy-1), the sequential float32 sum order, the sort and
     * the percentile are unchanged -> bit-identical output.
     * thread_local scratch: reused across frames, no per-frame mallocs. */
    thread_local std::vector<float> tbuf, rowbuf;

    const int XB = 64;
    tbuf.resize((size_t)XB * 3 * (size_t)(dy > 0 ? dy : 1));
    rowbuf.resize((size_t)(dx > 0 ? dx : 1));

    for (int band = 0; band < 2; ++band) {
        const int ybase = (band == 0) ? 0 : h - dy;
        float* outm = (band == 0) ? top : bot;
        for (int x0 = 0; x0 < w; x0 += XB) {
            const int xn = std::min(XB, w - x0);
            for (int k = 0; k < dy; ++k) {
                const float* src = in + ((size_t)(ybase + k) * w + x0) * 3;
                for (int x = 0; x < xn; ++x) {
                    tbuf[((size_t)x) * dy + k] = src[x * 3 + 0];
                    tbuf[((size_t)(xn + x)) * dy + k] = src[x * 3 + 1];
                    tbuf[((size_t)(2 * xn + x)) * dy + k] = src[x * 3 + 2];
                }
            }
            for (int x = 0; x < xn; ++x) {
                for (int c = 0; c < 3; ++c) {
                    float* col = &tbuf[((size_t)c * xn + x) * dy];
                    float s = col[0];
                    for (int k = 1; k < dy; ++k) s = (float)(s + col[k]);
                    const float mean = (float)(s / (float)dy);
                    std::sort(col, col + dy);
                    const float bright = percentile90_sorted(col, dy);
                    outm[(size_t)(x0 + x) * 3 + c] =
                        (float)((float)(mean * 0.4f) + (float)(bright * 0.6f));
                }
            }
        }
    }

    for (int y = 0; y < h; ++y) {
        for (int c = 0; c < 3; ++c) {
            float* rowbuf_d = rowbuf.data();
            for (int k = 0; k < dx; ++k) rowbuf_d[k] = in[((size_t)y * w + k) * 3 + c];
            float s = rowbuf_d[0];
            for (int k = 1; k < dx; ++k) s = (float)(s + rowbuf_d[k]);
            const float mean = (float)(s / (float)dx);
            std::sort(rowbuf_d, rowbuf_d + dx);
            const float bright = percentile90_sorted(rowbuf_d, dx);
            left[(size_t)y * 3 + c] = (float)((float)(mean * 0.4f) + (float)(bright * 0.6f));

            for (int k = 0; k < dx; ++k) rowbuf_d[k] = in[((size_t)y * w + (w - dx + k)) * 3 + c];
            s = rowbuf_d[0];
            for (int k = 1; k < dx; ++k) s = (float)(s + rowbuf_d[k]);
            const float meanr = (float)(s / (float)dx);
            std::sort(rowbuf_d, rowbuf_d + dx);
            const float brightr = percentile90_sorted(rowbuf_d, dx);
            right[(size_t)y * 3 + c] = (float)((float)(meanr * 0.4f) + (float)(brightr * 0.6f));
        }
    }
}

void spx_ambilight_weights(int h, int w, int dx, int dy, double power,
                           float* ytop, float* ybot, float* xleft, float* xright)
{
    const float fdy = (float)dy, fdx = (float)dx;
    const float fpow = (float)power;
    for (int y = 0; y < h; ++y) {
        const float yd = (float)y;
        const float a = (float)(1.0f - clipf((float)(yd / fdy), 0.0f, 1.0f));
        const float b = (float)(1.0f - clipf((float)(((float)(h - 1) - yd) / fdy), 0.0f, 1.0f));
        ytop[y] = powf(a, fpow);
        ybot[y] = powf(b, fpow);
    }
    for (int x = 0; x < w; ++x) {
        const float xd = (float)x;
        const float a = (float)(1.0f - clipf((float)(xd / fdx), 0.0f, 1.0f));
        const float b = (float)(1.0f - clipf((float)(((float)(w - 1) - xd) / fdx), 0.0f, 1.0f));
        xleft[x] = powf(a, fpow);
        xright[x] = powf(b, fpow);
    }
}

/* =================================================== shared CPU helpers ====
 * (also used by the GPU backend for stages it keeps on the CPU:
 *  ambilight edge colors, luma stats, reductions) */

SP_API int sp_version(void) { return SP_VERSION; }

SP_API void sp_set_threads(int n)
{
    if (n >= 1) g_num_threads = n;
    else if (n == 0) g_num_threads = (int)std::thread::hardware_concurrency();
}

/* avg/peak nits: peak bit-exact; avg accumulated in double (display-only,
 * numpy's float32 pairwise reduce is SIMD-width dependent - see docs). */
SP_API void sp_luma_stats(const void* rgb, int64_t n, double* avg_nits, double* peak_nits)
{
    const float* p = (const float*)rgb;
    double sum = 0.0;
    float peak = 0.0f;
    bool any_nan = false;

    for (int64_t i = 0; i < n; ++i) {
        const float l = (float)((float)((float)(p[3 * i] * 0.2126f) + (float)(p[3 * i + 1] * 0.7152f)) + (float)(p[3 * i + 2] * 0.0722f));
        sum += (double)l;
        if (std::isnan(l)) any_nan = true;
        else if (i == 0 || !(l <= peak)) peak = l;
    }

    if (any_nan) {
        *avg_nits = NAN;
        *peak_nits = NAN;
        return;
    }
    /* the app computes float(np.mean(lum) * 80.0): np.mean/np.max return a
     * float32 SCALAR and numpy scalar * python float promotes to float64,
     * so the *80 multiply happens in double, not float32 */
    const float mean32 = (n > 0) ? (float)(sum / (double)n) : 0.0f;
    *avg_nits = (double)mean32 * 80.0;
    *peak_nits = (double)peak * 80.0;
}

/* =================================================================== CPU */

/* PQ apply: x = clip(in*80, 0, 10000) in float32, fp32 interp, out f32 */
SP_API void sp_pq_apply(const void* in, int64_t n, int mode,
                        const float* nits, int64_t n_nits,
                        const float* mono,
                        const float* vr, const float* vg, const float* vb,
                        void* out /* float32 */)
{
    InterpTables tmono, tr, tg, tb;
    if (mode == 0) tmono.init(nits, mono, n_nits);
    else {
        tr.init(nits, vr, n_nits);
        tg.init(nits, vg, n_nits);
        tb.init(nits, vb, n_nits);
    }
    float* o = (float*)out;
    const float* p = (const float*)in;

    parallel_for(n, 262144, [&](int64_t a, int64_t b) {
        for (int64_t i = a; i < b; ++i) {
            for (int c = 0; c < 3; ++c) {
                const float x = clipf((float)(p[i * 3 + c] * 80.0f), 0.0f, 10000.0f);
                if (mode == 0) {
                    o[i * 3 + c] = tmono.eval(x);
                } else {
                    const InterpTables& t = (c == 0) ? tb : (c == 1) ? tg : tr;
                    o[i * 3 + c] = t.eval(x);
                }
            }
        }
    });
}

/* clip + optional gamma (non-PQ tonemap, float32) */
SP_API void sp_tonemap_clip_gamma(const void* in, int64_t n, double clip_nits,
                                  double gamma, int gamma_enabled, void* out)
{
    const float* p = (const float*)in;
    float* o = (float*)out;
    const float fc = (float)clip_nits;
    const float eg = (float)(1.0 / gamma);
    parallel_for(n * 3, 1 << 20, [&](int64_t a, int64_t b) {
        for (int64_t i = a; i < b; ++i) {
            const float nits = clipf((float)(p[i] * 80.0f), 0.0f, fc);
            const float norm = (float)(nits / fc);
            o[i] = gamma_enabled ? powf(norm, eg) : norm;
        }
    });
}

/* standard gamma: np.power(tensor, 1.0/gamma) in float32 */
SP_API void sp_gamma_pow(const void* in, int64_t n, double gamma, void* out)
{
    const float* p = (const float*)in;
    float* o = (float*)out;
    const float eg = (float)(1.0 / gamma);
    const int64_t total = n * 3;
    parallel_for(total, 1 << 20, [&](int64_t a, int64_t b) {
        for (int64_t i = a; i < b; ++i) o[i] = powf(p[i], eg);
    });
}

/* custom gamma: 64-point curves (values 0..255), fp32-cap interp.
 * xp = float32(np.linspace(0,1,64)) - identical table on CPU and GPU;
 * fp = (float32 curve) / 255.0f (single float32 rounding); out float32. */
SP_API void sp_custom_gamma(const void* in, int64_t n, int mode,
                            const float* mono, const float* vr, const float* vg, const float* vb,
                            void* out /* float32 */)
{
    static const int64_t NP = 64;
    float xp[NP];
    const double step = linspace_step(NP);
    for (int64_t i = 0; i < NP; ++i) xp[i] = linspace_f32(i, NP, step);

    float fp_mono[NP], fp_r[NP], fp_g[NP], fp_b[NP];
    auto prep = [&](const float* curve, float* dst) {
        /* numpy: (float32 array) / 255.0 -> float32 loop (weak scalar),
         * single float32 rounding - do NOT divide in double */
        for (int64_t i = 0; i < NP; ++i) dst[i] = (float)(curve[i] / 255.0f);
    };

    InterpTables tmono, tr, tg, tb;
    if (mode == 0) {
        prep(mono, fp_mono);
        tmono.init(xp, fp_mono, NP);
    } else {
        prep(vr, fp_r);
        prep(vg, fp_g);
        prep(vb, fp_b);
        tr.init(xp, fp_r, NP);
        tg.init(xp, fp_g, NP);
        tb.init(xp, fp_b, NP);
    }

    float* o = (float*)out;
    const float* p = (const float*)in;

    parallel_for(n, 262144, [&](int64_t a, int64_t b) {
        for (int64_t i = a; i < b; ++i) {
            for (int c = 0; c < 3; ++c) {
                const float x = p[i * 3 + c];
                if (mode == 0) {
                    o[i * 3 + c] = tmono.eval(x);
                } else {
                    const InterpTables& t = (c == 0) ? tb : (c == 1) ? tg : tr;
                    o[i * 3 + c] = t.eval(x);
                }
            }
        }
    });
}

/* trilinear LUT apply, float32 in/out (lut must be float32 - the app casts
 * external float64 LUTs to float32 at apply time, the fp32 cap) */
SP_API void sp_lut_apply(const void* in, int64_t n, const void* lut, int lut_size, void* out)
{
    lut_apply_impl((const float*)in, n, (const float*)lut, lut_size, (float*)out);
}

/* 3D calibration LUT generation (exact cache_optimizer port), float32 */
SP_API void sp_generate_lut(const float* cal, int size, float* out)
{
    generate_lut_impl(cal, size, out);
}

/* saturation (float32) */
SP_API void sp_saturation(const void* in, int64_t n, double strength, void* out)
{
    const float* p = (const float*)in;
    float* o = (float*)out;
    const float s = (float)strength;
    parallel_for(n, 262144, [&](int64_t a, int64_t b) {
        for (int64_t i = a; i < b; ++i) {
            const float c0 = p[i * 3], c1 = p[i * 3 + 1], c2 = p[i * 3 + 2];
            const float luma = (float)((float)((float)(c0 * 0.2126f) + (float)(c1 * 0.7152f)) + (float)(c2 * 0.0722f));
            for (int c = 0; c < 3; ++c) {
                o[i * 3 + c] = (float)(luma + (float)((float)(p[i * 3 + c] - luma) * s));
            }
        }
    });
}

/* clip(in * factor, 0, 1) with factor cast to float32 (weak scalar) */
SP_API void sp_mul_clip(const void* in, int64_t n, double factor, void* out)
{
    const float* p = (const float*)in;
    float* o = (float*)out;
    const float f = (float)factor;
    const int64_t total = n * 3;
    for (int64_t i = 0; i < total; ++i) o[i] = clipf((float)(p[i] * f), 0.0f, 1.0f);
}

/* clip(in * gain_map, 0, 1) (overheat gain) */
SP_API void sp_mul_map_clip(const void* in, int64_t n, const float* map, void* out)
{
    const float* p = (const float*)in;
    float* o = (float*)out;
    const int64_t total = n * 3;
    for (int64_t i = 0; i < total; ++i) o[i] = clipf((float)(p[i] * map[i / 3]), 0.0f, 1.0f);
}

/* np.clip(in, 0, 1) float32 */
SP_API void sp_clip01(const void* in, int64_t n, void* out)
{
    const float* p = (const float*)in;
    float* o = (float*)out;
    const int64_t total = n * 3;
    parallel_for(total, 1 << 20, [&](int64_t a, int64_t b) {
        for (int64_t i = a; i < b; ++i) o[i] = clipf(p[i], 0.0f, 1.0f);
    });
}

/* ambilight (optimized variant exact port, float32, CPU backend).
 * thread_local scratch buffers (resize to identical size = no allocation):
 * removes 8 small malloc/free pairs per frame per stream. */
SP_API void sp_ambilight(const void* in, int h, int w,
                         double percent, double power, void* out)
{
    const float* p = (const float*)in;
    float* o = (float*)out;
    std::memcpy(o, p, (size_t)h * w * 3 * sizeof(float));
    if (percent <= 0) return;

    int dx = (int)((double)w * percent);
    int dy = (int)((double)h * percent);
    if (dx < 1) dx = 1;
    if (dy < 1) dy = 1;

    thread_local std::vector<float> topm, botm, leftm, rightm;
    thread_local std::vector<float> ytop, ybot, xleft, xright;
    topm.resize((size_t)w * 3); botm.resize((size_t)w * 3);
    leftm.resize((size_t)h * 3); rightm.resize((size_t)h * 3);
    spx_ambilight_edges(p, h, w, dx, dy, topm.data(), botm.data(), leftm.data(), rightm.data());

    ytop.resize(h); ybot.resize(h); xleft.resize(w); xright.resize(w);
    spx_ambilight_weights(h, w, dx, dy, power, ytop.data(), ybot.data(), xleft.data(), xright.data());

    for (int y = 0; y < h; ++y) {
        const float yd = (float)y;
        const bool ymask = (yd < (float)dy) || (yd >= (float)(h - dy));
        for (int x = 0; x < w; ++x) {
            const float xd = (float)x;
            const bool xmask = (xd < (float)dx) || (xd >= (float)(w - dx));
            if (!(ymask || xmask)) continue;

            /* left-assoc grouping, identical to numpy + GPU kernel */
            float sw = (float)((float)(ytop[y] + ybot[y]) + xleft[x]);
            sw = (float)(sw + xright[x]);
            if (sw == 0.0f) sw = 1.0f;
            const float wt = (float)(ytop[y] / sw), wb = (float)(ybot[y] / sw);
            const float wl = (float)(xleft[x] / sw), wr = (float)(xright[x] / sw);

            const size_t oo = ((size_t)y * w + x) * 3;
            for (int c = 0; c < 3; ++c) {
                const float t1 = (float)(topm[(size_t)x * 3 + c] * wt);
                const float t2 = (float)(botm[(size_t)x * 3 + c] * wb);
                const float t3 = (float)(leftm[(size_t)y * 3 + c] * wl);
                const float t4 = (float)(rightm[(size_t)y * 3 + c] * wr);
                const float acc = (float)((float)((float)(t1 + t2) + t3) + t4);
                o[oo + c] = acc;
            }
        }
    }
}

/* (tensor * 255).astype(uint8) float32.
 * SSE fast path: mulps rounds per-lane identically to the scalar float32
 * multiply, cvttps truncates toward zero like np.astype. Lanes whose
 * truncated value lies in [0, 255] are packed directly (the same result as
 * (uint8_t)(uint32_t)t); NaN (cvttps -> INT_MIN), negatives and >= 256 fall
 * back to the original scalar numpy-wrap rule per lane. Bit-identical. */
SP_API void sp_to_u8(const void* in, int64_t n, void* out)
{
    const float* p = (const float*)in;
    uint8_t* o = (uint8_t*)out;
    const int64_t total = n * 3;
    parallel_for(total, 1 << 20, [&](int64_t a, int64_t b) {
        int64_t i = a;
        for (; i + 4 <= b; i += 4) {
            const __m128 y = _mm_mul_ps(_mm_loadu_ps(p + i), _mm_set1_ps(255.0f));
            __m128i t = _mm_cvttps_epi32(y);
            const __m128i bad = _mm_or_si128(
                _mm_cmplt_epi32(t, _mm_setzero_si128()),
                _mm_cmpgt_epi32(t, _mm_set1_epi32(255)));
            if (_mm_movemask_ps(_mm_castsi128_ps(bad)) == 0) {
                /* SSE2-only pack: t in [0,255] fits signed 16-bit exactly,
                 * the byte pack then saturates within 0..255 (no change) */
                const __m128i p16 = _mm_packs_epi32(t, t);
                const __m128i p8 = _mm_packus_epi16(p16, p16);
                const uint32_t v = (uint32_t)_mm_cvtsi128_si32(p8);
                std::memcpy(o + i, &v, 4);
            } else {
                for (int k = 0; k < 4; ++k) o[i + k] = to_u8((float)(p[i + k] * 255.0f));
            }
        }
        for (; i < b; ++i) o[i] = to_u8((float)(p[i] * 255.0f));
    });
}

/* flat[idx][:, [2,1,0]].ravel() -> DDP/sACN byte stream (BGR -> RGB).
 * The gather reads are random; prefetching the row 8 slots ahead hides the
 * cache miss latency. Output is unchanged. */
SP_API void sp_ddp_gather(const uint8_t* rgb_u8, int64_t npx,
                          const int32_t* idx, int64_t nled, uint8_t* out)
{
    (void)npx;
    parallel_for(nled, 65536, [&](int64_t a, int64_t b) {
        for (int64_t k = a; k < b; ++k) {
            if (k + 8 < b) {
                _mm_prefetch((const char*)(rgb_u8 + (int64_t)idx[k + 8] * 3), _MM_HINT_T0);
                _mm_prefetch((const char*)(out + (k + 8) * 3), _MM_HINT_T0);
            }
            const uint8_t* row = rgb_u8 + (int64_t)idx[k] * 3;
            out[k * 3 + 0] = row[2];
            out[k * 3 + 1] = row[1];
            out[k * 3 + 2] = row[0];
        }
    });
}

/* flat[idx] row gather (float32) */
SP_API void sp_gather_rows(const float* rgb, int64_t npx,
                           const int32_t* idx, int64_t nled, float* out)
{
    (void)npx;
    parallel_for(nled, 65536, [&](int64_t a, int64_t b) {
        for (int64_t k = a; k < b; ++k) {
            if (k + 8 < b) {
                _mm_prefetch((const char*)(rgb + (int64_t)idx[k + 8] * 3), _MM_HINT_T0);
                _mm_prefetch((const char*)(out + (k + 8) * 3), _MM_HINT_T0);
            }
            const float* row = rgb + (int64_t)idx[k] * 3;
            out[k * 3 + 0] = row[0];
            out[k * 3 + 1] = row[1];
            out[k * 3 + 2] = row[2];
        }
    });
}

/* np.where(mask[:, None], rgb, 0.0) float32 */
SP_API void sp_mask_zero(const float* rgb, int64_t n, const uint8_t* mask, float* out)
{
    for (int64_t k = 0; k < n; ++k) {
        const float v = mask[k] ? 1.0f : 0.0f;
        out[k * 3 + 0] = (float)(rgb[k * 3 + 0] * v);
        out[k * 3 + 1] = (float)(rgb[k * 3 + 1] * v);
        out[k * 3 + 2] = (float)(rgb[k * 3 + 2] * v);
    }
}

/* per-channel sums (double accumulators; display-only values - see header) */
SP_API void sp_sums(const float* rgb, int64_t n, double* s0, double* s1, double* s2)
{
    double a = 0.0, b = 0.0, c = 0.0;
    for (int64_t k = 0; k < n; ++k) {
        a += (double)rgb[k * 3 + 0];
        b += (double)rgb[k * 3 + 1];
        c += (double)rgb[k * 3 + 2];
    }
    *s0 = a;
    *s1 = b;
    *s2 = c;
}

/* fused flat[idx][mask] channel sums (power limit S-ma) */
SP_API void sp_gather_sums_masked(const float* rgb, int64_t npx, const int32_t* idx,
                                  int64_t nled, const uint8_t* mask,
                                  double* s0, double* s1, double* s2, int64_t* n_out)
{
    (void)npx;
    double a = 0.0, b = 0.0, c = 0.0;
    int64_t cnt = 0;
    for (int64_t k = 0; k < nled; ++k) {
        if (k + 8 < nled) {
            _mm_prefetch((const char*)(rgb + (int64_t)idx[k + 8] * 3), _MM_HINT_T0);
        }
        if (mask && !mask[k]) continue;
        const float* row = rgb + (int64_t)idx[k] * 3;
        a += (double)row[0];
        b += (double)row[1];
        c += (double)row[2];
        ++cnt;
    }
    *s0 = a;
    *s1 = b;
    *s2 = c;
    *n_out = cnt;
}
