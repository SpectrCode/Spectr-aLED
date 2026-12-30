/* Internal (non-exported) CPU helpers shared between spectr_proc.cpp and
 * spectr_proc_gpu.cpp so the GPU backend reuses the exact same float32
 * scalar code for the stages it keeps on the CPU (ambilight edge colors and
 * edge weights) - bit-identical results across backends by construction. */
#pragma once

#include <cstdint>

/* mean + 90p edge accumulation colors (fp32), sizes:
 * top/bot: w*3, left/right: h*3 */
void spx_ambilight_edges(const float* in, int h, int w, int dx, int dy,
                         float* top, float* bot, float* left, float* right);

/* per-row/column pow weights (fp32, np.float32 distances semantics) */
void spx_ambilight_weights(int h, int w, int dx, int dy, double power,
                           float* ytop, float* ybot, float* xleft, float* xright);
