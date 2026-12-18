/* Low-delay SVT-AV1 bridge for stage D latency: like scripts/live_svt.c, but
 *  - any per-block offsets (up to 8 distinct values = SVT segments),
 *  - CRF and aq-mode as parameters,
 *  - builds on Windows (Win32 threads / QueryPerformanceCounter) and POSIX.
 * Packets are timestamped in a receiver thread on the same monotonic clock. */
#include <EbSvtAv1Enc.h>
#include <libswscale/swscale.h>
#include <libavutil/pixfmt.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#include <windows.h>
#define EXPORT __declspec(dllexport)
typedef HANDLE thread_t;
#else
#include <pthread.h>
#include <time.h>
#define EXPORT
typedef pthread_t thread_t;
#endif

typedef struct {
    EbComponentType *enc;
    int width, height, frames, blocks;
    uint64_t *done_ns;
    uint32_t *sizes;
    uint8_t **payloads;
    int fps_n, fps_d;
    SvtAv1RoiMapEvt *events;
    uint8_t *maps;
    struct SwsContext *colors;
    thread_t receiver;
    int receiver_error;
} Live;

EXPORT uint64_t live_now(void) {
#ifdef _WIN32
    static LARGE_INTEGER freq;
    LARGE_INTEGER t;
    if (!freq.QuadPart) QueryPerformanceFrequency(&freq);
    QueryPerformanceCounter(&t);
    return (uint64_t)((double)t.QuadPart * 1e9 / (double)freq.QuadPart);
#else
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000000 + ts.tv_nsec;
#endif
}

static void receive_loop(Live *s) {
    while (1) {
        EbBufferHeaderType *packet = NULL;
        EbErrorType rc = svt_av1_enc_get_packet(s->enc, &packet, 0);
        uint64_t arrived = live_now();
        if (rc != EB_ErrorNone || packet == NULL) { s->receiver_error = 1; break; }
        if (packet->n_filled_len) {
            int64_t id = packet->pts;
            if (id < 0 || id >= s->frames || s->done_ns[id]) s->receiver_error = 2;
            else {
                s->done_ns[id] = arrived;
                s->sizes[id] = packet->n_filled_len;
                if (s->payloads) {
                    s->payloads[id] = malloc(packet->n_filled_len);
                    if (!s->payloads[id]) s->receiver_error = 3;
                    else memcpy(s->payloads[id], packet->p_buffer, packet->n_filled_len);
                }
            }
        }
        int eos = packet->flags & EB_BUFFERFLAG_EOS;
        svt_av1_enc_release_out_buffer(&packet);
        if (eos) break;
    }
}

#ifdef _WIN32
static DWORD WINAPI receive_packets(LPVOID arg) { receive_loop(arg); return 0; }
#else
static void *receive_packets(void *arg) { receive_loop(arg); return NULL; }
#endif

EXPORT Live *live_open(int width, int height, int frames, int fps_n, int fps_d, int roi, int capture,
                       uint64_t *done_ns, uint32_t *sizes, const char *crf, const char *aq_mode) {
    Live *s = calloc(1, sizeof(*s));
    if (!s) return NULL;
    s->width = width; s->height = height; s->frames = frames;
    s->done_ns = done_ns; s->sizes = sizes;
    s->fps_n = fps_n; s->fps_d = fps_d;
    if (capture && !(s->payloads = calloc(frames, sizeof(*s->payloads)))) goto failed;
    s->blocks = ((width + 63) / 64) * ((height + 63) / 64);
    s->colors = sws_getContext(width, height, AV_PIX_FMT_YUV420P, width, height,
                               AV_PIX_FMT_BGR24, SWS_BICUBIC, NULL, NULL, NULL);
    if (!s->colors) goto failed;
    if (roi) {
        s->events = calloc(frames, sizeof(*s->events));
        s->maps = calloc(frames, s->blocks);
        if (!s->events || !s->maps) goto failed;
    }
    EbSvtAv1EncConfiguration cfg;
    if (svt_av1_enc_init_handle(&s->enc, &cfg) != EB_ErrorNone) goto failed;
    cfg.source_width = width; cfg.source_height = height;
    cfg.frame_rate_numerator = fps_n; cfg.frame_rate_denominator = fps_d;
    cfg.enc_mode = 8; cfg.level_of_parallelism = 2; cfg.pred_structure = 1;
    cfg.look_ahead_distance = 0; cfg.enable_roi_map = roi;
    if (svt_av1_enc_parse_parameter(&cfg, "keyint", "100") != EB_ErrorNone ||
        svt_av1_enc_parse_parameter(&cfg, "crf", crf) != EB_ErrorNone ||
        svt_av1_enc_parse_parameter(&cfg, "aq-mode", aq_mode) != EB_ErrorNone ||
        svt_av1_enc_set_parameter(s->enc, &cfg) != EB_ErrorNone ||
        svt_av1_enc_init(s->enc) != EB_ErrorNone) goto failed;
#ifdef _WIN32
    s->receiver = CreateThread(NULL, 0, receive_packets, s, 0, NULL);
    if (!s->receiver) { svt_av1_enc_deinit(s->enc); goto failed; }
#else
    if (pthread_create(&s->receiver, NULL, receive_packets, s)) { svt_av1_enc_deinit(s->enc); goto failed; }
#endif
    return s;
failed:
    if (s->enc) svt_av1_enc_deinit_handle(s->enc);
    sws_freeContext(s->colors);
    free(s->payloads); free(s->events); free(s->maps); free(s);
    return NULL;
}

EXPORT int live_bgr(Live *s, uint8_t *yuv, uint8_t *bgr) {
    size_t y_size = (size_t)s->width * s->height;
    const uint8_t *src[4] = {yuv, yuv + y_size, yuv + y_size * 5 / 4, NULL};
    int in_stride[4] = {s->width, s->width / 2, s->width / 2, 0};
    uint8_t *dst[4] = {bgr, NULL, NULL, NULL};
    int out_stride[4] = {s->width * 3, 0, 0, 0};
    return sws_scale(s->colors, (const uint8_t *const *)src, in_stride, 0, s->height, dst, out_stride) == s->height ? 0 : -1;
}

/* offsets: one int16 per 64x64 block; at most 8 distinct values. */
EXPORT int live_submit(Live *s, int id, uint8_t *yuv, const int16_t *offsets) {
    if (id < 0 || id >= s->frames || (s->events != NULL) != (offsets != NULL)) return -1;
    const int y_size = s->width * s->height;
    EbSvtIOFormat pic = {.luma=yuv, .cb=yuv+y_size, .cr=yuv+y_size*5/4,
                         .y_stride=s->width, .cb_stride=s->width/2, .cr_stride=s->width/2};
    EbBufferHeaderType frame = {.size=sizeof(frame), .p_buffer=(uint8_t *)&pic,
                                .n_filled_len=y_size*3/2, .pts=id, .pic_type=EB_AV1_INVALID_PICTURE};
    EbPrivDataNode node = {0};
    if (offsets) {
        SvtAv1RoiMapEvt *event = &s->events[id];
        memset(event, 0, sizeof(*event));
        event->start_picture_number = id;
        event->b64_seg_map = s->maps + (size_t)id * s->blocks;
        int16_t values[8];
        int count = 0;
        for (int b = 0; b < s->blocks; ++b) {
            int k = 0;
            while (k < count && values[k] != offsets[b]) ++k;
            if (k == count) {
                if (count == 8) return -2;
                values[count++] = offsets[b];
            }
            event->b64_seg_map[b] = (uint8_t)k;
        }
        for (int k = 0; k < count; ++k) event->seg_qp[k] = values[k];
        event->max_seg_id = (uint8_t)(count - 1);
        node.node_type = ROI_MAP_EVENT; node.data = event; node.size = sizeof(event);
        frame.p_app_private = &node;
    }
    return svt_av1_enc_send_picture(s->enc, &frame);
}

static void write_le(FILE *out, uint64_t v, int count) {
    for (int i = 0; i < count; ++i) { fputc((uint8_t)v, out); v >>= 8; }
}

static int write_ivf(Live *s, const char *path) {
    FILE *out = fopen(path, "wb");
    if (!out) return -1;
    fwrite("DKIF", 1, 4, out); write_le(out, 0, 2); write_le(out, 32, 2);
    fwrite("AV01", 1, 4, out); write_le(out, s->width, 2); write_le(out, s->height, 2);
    write_le(out, s->fps_n, 4); write_le(out, s->fps_d, 4);
    write_le(out, s->frames, 4); write_le(out, 0, 4);
    for (int i = 0; i < s->frames; ++i) {
        if (!s->payloads[i]) { fclose(out); return -1; }
        write_le(out, s->sizes[i], 4); write_le(out, i, 8);
        fwrite(s->payloads[i], 1, s->sizes[i], out);
    }
    int error = ferror(out);
    return fclose(out) || error ? -1 : 0;
}

EXPORT int live_close(Live *s, const char *path) {
    EbBufferHeaderType eos = {.size=sizeof(eos), .flags=EB_BUFFERFLAG_EOS,
                              .pic_type=EB_AV1_INVALID_PICTURE};
    if (svt_av1_enc_send_picture(s->enc, &eos) != EB_ErrorNone) return -1;
#ifdef _WIN32
    WaitForSingleObject(s->receiver, INFINITE);
    CloseHandle(s->receiver);
#else
    pthread_join(s->receiver, NULL);
#endif
    int rc = s->receiver_error;
    if (!rc && path && write_ivf(s, path)) rc = 4;
    if (s->payloads) {
        for (int i = 0; i < s->frames; ++i) free(s->payloads[i]);
        free(s->payloads);
    }
    svt_av1_enc_deinit(s->enc);
    svt_av1_enc_deinit_handle(s->enc);
    sws_freeContext(s->colors);
    free(s->events); free(s->maps); free(s);
    return rc;
}
