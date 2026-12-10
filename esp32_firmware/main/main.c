/*
 * ESP32-S3 语音终端 v0.4
 *
 * 功能：
 *   1. Wi-Fi 连接 + UDP 自动发现电脑端 + WebSocket
 *   2. OLED(SSD1306) 显示电脑下发的点阵（中文由电脑渲染）
 *   3. 按住 BOOT 键录音（INMP441，16kHz 单声道），松开后分包上传
 *   4. 串口输入文字（备用）
 */
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <inttypes.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/event_groups.h"
#include "freertos/semphr.h"
#include "freertos/queue.h"
#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "driver/i2s_std.h"
#include "driver/usb_serial_jtag.h"
#include "esp_log.h"
#include "esp_wifi.h"
#include "esp_event.h"
#include "esp_netif.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "esp_heap_caps.h"
#include "esp_websocket_client.h"
#include "lwip/sockets.h"
#include "nvs_flash.h"
#include "cJSON.h"

#include "secrets.h"
#include "pins.h"

static const char *TAG = "terminal";

#define DISCOVERY_PORT   8766
#define WS_PORT_DEFAULT  8765
#define OLED_ADDR        0x3C
#define OLED_W           128
#define OLED_H           64
#define REC_RATE         16000
#define REC_MAX_SEC      5
#define CHUNK_BYTES      4096

/* ---------------- Wi-Fi ---------------- */
static EventGroupHandle_t s_wifi_events;
#define WIFI_CONNECTED_BIT BIT0
#define WIFI_FAILED_BIT    BIT1
static int s_retry = 0;
static TaskHandle_t s_wifi_task = NULL;

static esp_websocket_client_handle_t s_ws = NULL;
static char s_bridge_ip[32] = {0};
static volatile bool s_ws_connected = false;
static volatile bool s_approval_pending = false;
static char s_approval_id[32] = {0};
static char s_rx[40960];
static size_t s_rx_len = 0;

/* ---------------- OLED ---------------- */
static i2c_master_bus_handle_t s_bus = NULL;
static i2c_master_dev_handle_t s_oled = NULL;
static uint8_t s_fb[OLED_W * OLED_H / 8];
/* 长文本滚屏：最高 1024 像素（约 5 屏） */
static uint8_t s_scroll[OLED_W * 1024 / 8];
static uint8_t s_view[OLED_W * OLED_H / 8];
static int s_scroll_px = 0;
static int s_scroll_off = 0;
static volatile bool s_scroll_active = false;
static int64_t s_scroll_last = 0;
static SemaphoreHandle_t s_oled_mtx = NULL;
/* 电脑端推下来的两张状态图，断网时本地直接显示（板子没有字库） */
static uint8_t s_bmp_conn[OLED_W * OLED_H / 8];
static uint8_t s_bmp_lost[OLED_W * OLED_H / 8];
static volatile bool s_has_status = false;
/* 上电后、尚未连上电脑时的本地等待动画（不需要字库） */
static volatile bool s_boot_waiting = true;
static int s_boot_tick = 0;

static esp_err_t oled_write(bool is_data, const uint8_t *data, size_t len)
{
    uint8_t buf[132];
    if (len > sizeof(buf) - 1) {
        len = sizeof(buf) - 1;
    }
    buf[0] = is_data ? 0x40 : 0x00;
    memcpy(buf + 1, data, len);
    return i2c_master_transmit(s_oled, buf, len + 1, 100);
}

static void oled_cmd(uint8_t c) { oled_write(false, &c, 1); }

static void oled_flush(void);
static void oled_clear(void);
static void oled_hw_init(void);

static void oled_init(void)
{
    if (!s_oled_mtx) {
        s_oled_mtx = xSemaphoreCreateMutex();
    }
    i2c_master_bus_config_t bus_cfg = {
        .i2c_port = I2C_NUM_0,
        .sda_io_num = PIN_I2C_SDA,
        .scl_io_num = PIN_I2C_SCL,
        .clk_source = I2C_CLK_SRC_DEFAULT,
        .glitch_ignore_cnt = 7,
        .flags.enable_internal_pullup = true,
    };
    if (i2c_new_master_bus(&bus_cfg, &s_bus) != ESP_OK) {
        ESP_LOGE(TAG, "I2C 总线初始化失败");
        return;
    }
    i2c_device_config_t dev_cfg = {
        .dev_addr_length = I2C_ADDR_BIT_LEN_7,
        .device_address = OLED_ADDR,
        .scl_speed_hz = 400000,
    };
    if (i2c_master_bus_add_device(s_bus, &dev_cfg, &s_oled) != ESP_OK) {
        ESP_LOGE(TAG, "OLED 设备挂载失败");
        return;
    }

    esp_err_t probe = i2c_master_probe(s_bus, OLED_ADDR, 200);
    ESP_LOGI(TAG, "OLED 地址 0x%02X 探测: %s", OLED_ADDR,
             probe == ESP_OK ? "有应答" : "无应答（检查 SDA/SCL/供电）");

    oled_hw_init();
    /* 短闪一下表示屏幕已在工作（以前的 6 秒黑白交替容易被当成花屏） */
    memset(s_fb, 0xFF, sizeof(s_fb));
    oled_flush();
    vTaskDelay(pdMS_TO_TICKS(150));
    memset(s_fb, 0, sizeof(s_fb));
    oled_flush();
    ESP_LOGI(TAG, "OLED 初始化完成");
}

static void oled_flush(void)
{
    if (!s_oled) {
        return;
    }
    for (int page = 0; page < OLED_H / 8; page++) {
        oled_cmd(0xB0 + page);
        oled_cmd(0x00);
        oled_cmd(0x10);
        for (int off = 0; off < OLED_W; off += 32) {
            oled_write(true, s_fb + page * OLED_W + off, 32);
        }
    }
}

static void oled_clear(void) { memset(s_fb, 0, sizeof(s_fb)); oled_flush(); }

/* 重新发送 SSD1306 初始化序列并清屏。
 * 用于上电后屏幕显示异常时远程恢复（电脑端每次连上都会发一次） */
static void oled_hw_init(void)
{
    if (!s_oled) {
        return;
    }
    const uint8_t init_seq[] = {
        0xAE, 0x20, 0x00, 0xB0, 0xC8, 0x00, 0x10, 0x40, 0x81, 0xFF,
        0xA1, 0xA6, 0xA8, 0x3F, 0xA4, 0xD3, 0x00, 0xD5, 0x80, 0xD9,
        0xF1, 0xDA, 0x12, 0xDB, 0x40, 0x8D, 0x14, 0xAF
    };
    for (size_t i = 0; i < sizeof(init_seq); i++) {
        oled_cmd(init_seq[i]);
    }
    vTaskDelay(pdMS_TO_TICKS(20));
    s_scroll_active = false;
    memset(s_fb, 0, sizeof(s_fb));
    oled_flush();
}

/* 整帧替换（带互斥，避免滚屏与新消息同时写显存） */
static void oled_show(const uint8_t *fb)
{
    if (s_oled_mtx) xSemaphoreTake(s_oled_mtx, portMAX_DELAY);
    memcpy(s_fb, fb, sizeof(s_fb));
    oled_flush();
    if (s_oled_mtx) xSemaphoreGive(s_oled_mtx);
}

/* 按当前偏移从长图中取出 64 像素的视口 */
static void scroll_render_view(void)
{
    const int pages = OLED_H / 8;
    for (int p = 0; p < pages; p++) {
        int row = p * 8 + s_scroll_off;
        int page_idx = row / 8;
        int sh = row % 8;
        const uint8_t *src0 = s_scroll + page_idx * OLED_W;
        const uint8_t *src1 = ((page_idx + 1) * 8 < s_scroll_px) ? src0 + OLED_W : NULL;
        uint8_t *dst = s_view + p * OLED_W;
        if (src1) {
            for (int x = 0; x < OLED_W; x++) {
                uint16_t v = (uint16_t)src0[x] | ((uint16_t)src1[x] << 8);
                dst[x] = (uint8_t)(v >> sh);
            }
        } else if (sh == 0) {
            memcpy(dst, src0, OLED_W);
        } else {
            for (int x = 0; x < OLED_W; x++) {
                dst[x] = (uint8_t)(src0[x] >> sh);
            }
        }
    }
}

/* 在页格式显存里点亮一个像素 */
static void fb_pixel(uint8_t *fb, int x, int y)
{
    if (x < 0 || x >= OLED_W || y < 0 || y >= OLED_H) {
        return;
    }
    fb[(y / 8) * OLED_W + x] |= (uint8_t)(1 << (y % 8));
}

static void fb_rect(uint8_t *fb, int x, int y, int w, int h)
{
    for (int dy = 0; dy < h; dy++) {
        for (int dx = 0; dx < w; dx++) {
            fb_pixel(fb, x + dx, y + dy);
        }
    }
}

/* 等待帧：下方四个方块依次亮起，表示“正在找电脑” */
static void draw_wait_frame(int step)
{
    memset(s_view, 0, sizeof(s_view));
    for (int i = 0; i < 4; i++) {
        if (i == step % 4) {
            fb_rect(s_view, 44 + i * 12, 34, 8, 8);
        }
    }
    oled_show(s_view);
}

/* 每 120 ms 下移 1 像素，到底自动停 */
static void scroll_task(void *arg)
{
    while (1) {
        vTaskDelay(pdMS_TO_TICKS(40));
        if (!s_scroll_active && s_boot_waiting && !s_ws_connected && s_oled) {
            int64_t now0 = esp_timer_get_time();
            if (now0 - s_scroll_last > 250000) {
                s_scroll_last = now0;
                draw_wait_frame(s_boot_tick++);
            }
            continue;
        }
        if (!s_scroll_active) {
            continue;
        }
        int64_t now = esp_timer_get_time();
        if (now - s_scroll_last < 120000) {
            continue;
        }
        s_scroll_last = now;
        if (s_scroll_off + OLED_H < s_scroll_px) {
            s_scroll_off++;
            scroll_render_view();
            oled_show(s_view);
        } else {
            s_scroll_active = false;
            ESP_LOGI(TAG, "滚动到底");
        }
    }
}

/* 录音进度条（不依赖字体） */
static void oled_progress(int percent)
{
    s_scroll_active = false;
    memset(s_fb, 0, sizeof(s_fb));
    /* 边框 */
    for (int x = 0; x < OLED_W; x++) {
        s_fb[x] |= 0x01;
        s_fb[7 * OLED_W + x] |= 0x80;
    }
    for (int p = 0; p < OLED_H / 8; p++) {
        s_fb[p * OLED_W] |= 0xFF;
        s_fb[p * OLED_W + OLED_W - 1] |= 0xFF;
    }
    /* 进度 */
    int w = (OLED_W - 4) * percent / 100;
    for (int p = 3; p < 5; p++) {
        for (int x = 2; x < 2 + w; x++) {
            s_fb[p * OLED_W + x] = 0xFF;
        }
    }
    oled_flush();
}

/* ---------------- base64 ---------------- */
static const char B64[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

static size_t b64_encode(const uint8_t *in, size_t len, char *out)
{
    size_t o = 0;
    for (size_t i = 0; i < len; i += 3) {
        uint32_t v = (uint32_t)in[i] << 16;
        if (i + 1 < len) v |= (uint32_t)in[i + 1] << 8;
        if (i + 2 < len) v |= in[i + 2];
        out[o++] = B64[(v >> 18) & 0x3F];
        out[o++] = B64[(v >> 12) & 0x3F];
        out[o++] = (i + 1 < len) ? B64[(v >> 6) & 0x3F] : '=';
        out[o++] = (i + 2 < len) ? B64[v & 0x3F] : '=';
    }
    out[o] = 0;
    return o;
}

static int b64_val(char c)
{
    if (c >= 'A' && c <= 'Z') return c - 'A';
    if (c >= 'a' && c <= 'z') return c - 'a' + 26;
    if (c >= '0' && c <= '9') return c - '0' + 52;
    if (c == '+') return 62;
    if (c == '/') return 63;
    return -1;
}

static size_t b64_decode(const char *in, uint8_t *out, size_t out_max)
{
    size_t o = 0;
    int quad[4], q = 0;
    for (const char *p = in; *p; p++) {
        if (*p == '=') {
            if (q >= 2) {
                uint32_t v = ((uint32_t)quad[0] << 18) | ((uint32_t)quad[1] << 12) |
                             ((q > 2 ? (uint32_t)quad[2] : 0) << 6);
                if (o < out_max) out[o++] = (v >> 16) & 0xFF;
                if (q > 2 && o < out_max) out[o++] = (v >> 8) & 0xFF;
            }
            break;
        }
        int v = b64_val(*p);
        if (v < 0) continue;
        quad[q++] = v;
        if (q == 4) {
            uint32_t vv = ((uint32_t)quad[0] << 18) | ((uint32_t)quad[1] << 12) |
                          ((uint32_t)quad[2] << 6) | (uint32_t)quad[3];
            if (o < out_max) out[o++] = (vv >> 16) & 0xFF;
            if (o < out_max) out[o++] = (vv >> 8) & 0xFF;
            if (o < out_max) out[o++] = vv & 0xFF;
            q = 0;
        }
    }
    return o;
}

/* ---------------- 麦克风 ---------------- */
static i2s_chan_handle_t s_mic = NULL;
static int16_t *s_rec = NULL;

static void mic_init(void)
{
    i2s_chan_config_t chan_cfg = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0, I2S_ROLE_MASTER);
    /* 录音时要刷屏，默认 DMA 只能缓冲约 90 ms；加大到约 250 ms 避免丢样本 */
    chan_cfg.dma_desc_num = 8;
    chan_cfg.dma_frame_num = 512;
    if (i2s_new_channel(&chan_cfg, NULL, &s_mic) != ESP_OK) {
        ESP_LOGE(TAG, "I2S 通道创建失败");
        return;
    }
    i2s_std_config_t std_cfg = {
        .clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(REC_RATE),
        .slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_STEREO),
        .gpio_cfg = {
            .mclk = I2S_GPIO_UNUSED,
            .bclk = PIN_I2S_BCLK,
            .ws = PIN_I2S_LRCLK,
            .dout = I2S_GPIO_UNUSED,
            .din = PIN_I2S_DIN,
            .invert_flags = { false, false, false },
        },
    };
    if (i2s_channel_init_std_mode(s_mic, &std_cfg) != ESP_OK ||
        i2s_channel_enable(s_mic) != ESP_OK) {
        ESP_LOGE(TAG, "I2S 初始化失败");
        s_mic = NULL;
        return;
    }
    s_rec = heap_caps_malloc(REC_RATE * 2 * REC_MAX_SEC, MALLOC_CAP_SPIRAM);
    if (!s_rec) {
        ESP_LOGE(TAG, "录音缓冲分配失败");
    }
    ESP_LOGI(TAG, "麦克风就绪（16kHz）");
}

/* ---------------- 扬声器（MAX98357A） ---------------- */

/* 功放的 BCLK/LRC/DIN 如果悬空，MAX98357A 会把干扰当成音频放大，
   听感就是持续的沙沙声或嗡嗡声。这里把 I2S 发送通道常开并向里面送 0，
   功放收到的是“合法的静音”，底噪随之消失。将来做 TTS 时，
   只需把这段静音换成真正的音频数据即可。 */
static i2s_chan_handle_t s_spk = NULL;

/* 播放队列：每块音频 = 16 位 PCM 样本数组，播放完立即释放 */
typedef struct {
    int16_t *data;
    size_t len;
} pcm_block_t;
static QueueHandle_t s_pcm_q = NULL;
static volatile bool s_tts_playing = false;   /* 正在播报 */
static volatile bool s_tts_flush = false;     /* 请求清空功放 DMA */
static volatile bool s_tts_active = false;    /* 本次播报是否仍在接收数据 */

static void spk_init(void)
{
    i2s_chan_config_t chan_cfg = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_1, I2S_ROLE_MASTER);
    chan_cfg.auto_clear = true;   /* DMA 欠载时输出 0，而不是重放旧数据 */
    if (i2s_new_channel(&chan_cfg, &s_spk, NULL) != ESP_OK) {
        ESP_LOGE(TAG, "扬声器 I2S 通道创建失败");
        s_spk = NULL;
        return;
    }
    i2s_std_config_t std_cfg = {
        .clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(16000),
        .slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_MONO),
        .gpio_cfg = {
            .mclk = I2S_GPIO_UNUSED,
            .bclk = PIN_I2S_SPK_BCLK,
            .ws = PIN_I2S_SPK_LRCLK,
            .dout = PIN_I2S_SPK_DOUT,
            .din = I2S_GPIO_UNUSED,
        },
    };
    if (i2s_channel_init_std_mode(s_spk, &std_cfg) != ESP_OK ||
        i2s_channel_enable(s_spk) != ESP_OK) {
        ESP_LOGE(TAG, "扬声器 I2S 初始化失败");
        s_spk = NULL;
        return;
    }
    s_pcm_q = xQueueCreate(64, sizeof(pcm_block_t));
    ESP_LOGI(TAG, "扬声器已就绪（16 kHz 单声道，待命）");
}

/* 打断当前播报（按键说话时调用） */
static void tts_stop(void)
{
    if (!s_pcm_q) return;
    s_tts_active = false;   /* 后续到达的分块全部丢弃 */
    pcm_block_t b;
    while (xQueueReceive(s_pcm_q, &b, 0) == pdTRUE) {
        free(b.data);
    }
    s_tts_flush = true;   /* 让播放任务把 DMA 里残留的音频丢掉 */
}

static void tts_push(int16_t *data, size_t len)
{
    pcm_block_t b = { .data = data, .len = len };
    s_tts_playing = true;
    if (!s_pcm_q || xQueueSend(s_pcm_q, &b, 0) != pdTRUE) {
        free(data);
        ESP_LOGW(TAG, "播放队列已满，丢弃一块音频");
    }
}

/* 播放任务：有音频就播音频，没有就喂静音（保持功放时钟有效） */
static void spk_task(void *arg)
{
    static int16_t zeros[320];   /* 20 ms @ 16 kHz */
    pcm_block_t b;
    size_t written = 0;
    while (1) {
        if (s_tts_flush) {
            s_tts_flush = false;
            if (s_spk) {              /* 停掉并重开通道：DMA 里的旧音频立刻作废 */
                i2s_channel_disable(s_spk);
                i2s_channel_enable(s_spk);
            }
        }
        if (s_pcm_q && xQueueReceive(s_pcm_q, &b, 0) == pdTRUE) {
            i2s_channel_write(s_spk, b.data, b.len, &written, pdMS_TO_TICKS(1000));
            free(b.data);
        } else {
            i2s_channel_write(s_spk, zeros, sizeof(zeros), &written, pdMS_TO_TICKS(200));
            s_tts_playing = false;    /* 队列已空，播报结束 */
        }
    }
}

static void send_audio(void)
{
    static int32_t raw[512];
    size_t bytes = 0;
    size_t pcm_samples = 0;
    size_t total_samples = REC_RATE * REC_MAX_SEC;
    int64_t last_ui = 0;
    bool was_playing = s_tts_playing;
    tts_stop();                              /* 一按键立刻停播 */
    if (was_playing) {
        vTaskDelay(pdMS_TO_TICKS(120));      /* 等功放里残留的声音消散 */
    }
    size_t skip_left = was_playing ? (REC_RATE * 80 / 1000) : 0;   /* 丢掉前 80 ms */

    oled_progress(0);
    while (gpio_get_level(PIN_BTN_TALK) == 0 && pcm_samples < total_samples) {
        if (i2s_channel_read(s_mic, raw, sizeof(raw), &bytes, pdMS_TO_TICKS(200)) == ESP_OK) {
            size_t n = bytes / 4;
            /* 立体声：每两个 32 位字是一帧（左、右），取左声道 */
            for (size_t i = 0; i + 1 < n && pcm_samples < total_samples; i += 2) {
                if (skip_left > 0) { skip_left--; continue; }
                int32_t v = raw[i] >> 16;
                s_rec[pcm_samples++] = (int16_t)v;
            }
        }
        int64_t now = esp_timer_get_time();
        if (now - last_ui > 400000) {
            last_ui = now;
            oled_progress((int)(pcm_samples * 100 / total_samples));
        }
    }

    size_t pcm_bytes = pcm_samples * 2;
    int peak = 0;
    for (size_t i = 0; i < pcm_samples; i++) {
        int v = s_rec[i] < 0 ? -s_rec[i] : s_rec[i];
        if (v > peak) peak = v;
    }
    ESP_LOGI(TAG, "录音结束: %.1f 秒, 峰值 %d", (float)pcm_samples / REC_RATE, peak);
    oled_progress(100);

    if (pcm_bytes == 0 || peak < 200) {
        ESP_LOGW(TAG, "音量过低，可能麦克风未接好");
        return;
    }

    char *b64 = malloc(CHUNK_BYTES * 4 / 3 + 8);
    if (!b64) return;
    size_t seq = 0;
    for (size_t off = 0; off < pcm_bytes; off += CHUNK_BYTES) {
        size_t n = pcm_bytes - off;
        if (n > CHUNK_BYTES) n = CHUNK_BYTES;
        b64_encode((const uint8_t *)s_rec + off, n, b64);
        cJSON *root = cJSON_CreateObject();
        cJSON_AddStringToObject(root, "type", "audio_chunk");
        cJSON_AddNumberToObject(root, "seq", seq++);
        cJSON_AddNumberToObject(root, "rate", REC_RATE);
        cJSON_AddBoolToObject(root, "last", off + n >= pcm_bytes);
        cJSON_AddStringToObject(root, "data", b64);
        char *js = cJSON_PrintUnformatted(root);
        if (js) {
            esp_websocket_client_send_text(s_ws, js, strlen(js), pdMS_TO_TICKS(5000));
            cJSON_free(js);
        }
        cJSON_Delete(root);
    }
    free(b64);
    ESP_LOGI(TAG, "音频已上传 %u 字节", (unsigned)pcm_bytes);
}

static void talk_task(void *arg)
{
    gpio_config_t io = {
        .pin_bit_mask = 1ULL << PIN_BTN_TALK,
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_ENABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    gpio_config(&io);

    bool last = false;
    int64_t press_start = 0;

    while (1) {
        bool pressed = gpio_get_level(PIN_BTN_TALK) == 0;

        /* 有待审批的请求时，按键用于授权而不是录音 */
        if (s_approval_pending) {
            if (pressed && !last) {
                press_start = esp_timer_get_time();
            } else if (!pressed && last && press_start > 0) {
                int64_t held_ms = (esp_timer_get_time() - press_start) / 1000;
                bool approve = held_ms > 800;
                char id_copy[32];
                strncpy(id_copy, s_approval_id, sizeof(id_copy) - 1);
                id_copy[sizeof(id_copy) - 1] = 0;
                s_approval_pending = false;
                press_start = 0;

                bool numeric = true;
                for (const char *q = id_copy; *q; q++) {
                    if (*q < '0' || *q > '9') { numeric = false; break; }
                }
                char buf[96];
                if (numeric) {
                    snprintf(buf, sizeof(buf), "{\"type\":\"approval_reply\",\"id\":%s,\"approve\":%s}",
                             id_copy, approve ? "true" : "false");
                } else {
                    snprintf(buf, sizeof(buf), "{\"type\":\"approval_reply\",\"id\":\"%s\",\"approve\":%s}",
                             id_copy, approve ? "true" : "false");
                }
                if (s_ws_connected) {
                    esp_websocket_client_send_text(s_ws, buf, strlen(buf), pdMS_TO_TICKS(2000));
                }
                ESP_LOGW(TAG, "审批结果: %s (按住 %d ms)", approve ? "允许" : "拒绝", (int)held_ms);
            }
            last = pressed;
            vTaskDelay(pdMS_TO_TICKS(30));
            continue;
        }

        if (pressed && !last) {
            vTaskDelay(pdMS_TO_TICKS(30));
            if (gpio_get_level(PIN_BTN_TALK) == 0) {
                if (!s_ws_connected || !s_mic || !s_rec) {
                    ESP_LOGW(TAG, "未就绪（WS 或麦克风）");
                } else {
                    ESP_LOGI(TAG, "开始录音，松开结束");
                    send_audio();
                }
            }
        }
        last = pressed;
        vTaskDelay(pdMS_TO_TICKS(50));
    }
}

/* ---------------- 服务端消息 ---------------- */
static void handle_server_json(const char *json)
{
    cJSON *root = cJSON_Parse(json);
    if (!root) {
        ESP_LOGW(TAG, "收到非 JSON: %.80s", json);
        return;
    }
    cJSON *type = cJSON_GetObjectItem(root, "type");
    const char *t = cJSON_IsString(type) ? type->valuestring : "";

    if (strcmp(t, "display") == 0) {
        cJSON *b64 = cJSON_GetObjectItem(root, "bmp");
        if (cJSON_IsString(b64)) {
            uint8_t tmp[OLED_W * OLED_H / 8 + 8];
            size_t n = b64_decode(b64->valuestring, tmp, sizeof(tmp));
            ESP_LOGI(TAG, "屏幕数据: base64 %d 字符 -> 解码 %d 字节",
                     (int)strlen(b64->valuestring), (int)n);
            if (n >= sizeof(s_fb)) {
                s_scroll_active = false;
                oled_show(tmp);
                ESP_LOGI(TAG, "屏幕已刷新");
            } else {
                ESP_LOGW(TAG, "屏幕数据长度不足，忽略");
            }
        }
    } else if (strcmp(t, "local_status") == 0) {
        cJSON *c1 = cJSON_GetObjectItem(root, "conn");
        cJSON *c2 = cJSON_GetObjectItem(root, "lost");
        if (cJSON_IsString(c1) && cJSON_IsString(c2)) {
            uint8_t tmp[OLED_W * OLED_H / 8 + 8];
            size_t n1 = b64_decode(c1->valuestring, tmp, sizeof(tmp));
            if (n1 >= sizeof(s_bmp_conn)) {
                memcpy(s_bmp_conn, tmp, sizeof(s_bmp_conn));
            }
            size_t n2 = b64_decode(c2->valuestring, tmp, sizeof(tmp));
            if (n2 >= sizeof(s_bmp_lost)) {
                memcpy(s_bmp_lost, tmp, sizeof(s_bmp_lost));
            }
            s_has_status = (n1 >= sizeof(s_bmp_conn) && n2 >= sizeof(s_bmp_lost));
            ESP_LOGI(TAG, "状态图已缓存: %s", s_has_status ? "成功" : "失败");
        }
    } else if (strcmp(t, "display_init") == 0) {
        ESP_LOGW(TAG, "收到屏幕重初始化指令");
        oled_hw_init();
    } else if (strcmp(t, "display_scroll") == 0) {
        cJSON *b64 = cJSON_GetObjectItem(root, "bmp");
        if (cJSON_IsString(b64)) {
            size_t n = b64_decode(b64->valuestring, s_scroll, sizeof(s_scroll));
            if (n >= OLED_W) {
                s_scroll_px = (int)(n / OLED_W) * 8;
                s_scroll_off = 0;
                s_scroll_last = 0;
                s_scroll_active = true;
                scroll_render_view();
                oled_show(s_view);
                ESP_LOGI(TAG, "滚开始: %d 字节 -> %d 像素", (int)n, s_scroll_px);
            } else {
                ESP_LOGW(TAG, "滚动数据太短: %d", (int)n);
            }
        }
    } else if (strcmp(t, "assistant_text") == 0) {
        cJSON *text = cJSON_GetObjectItem(root, "text");
        cJSON *cost = cJSON_GetObjectItem(root, "cost_ms");
        ESP_LOGI(TAG, "==== Codex 回复 (%d ms) ====", cJSON_IsNumber(cost) ? cost->valueint : 0);
        if (cJSON_IsString(text)) {
            ESP_LOGI(TAG, "%s", text->valuestring);
        }
    } else if (strcmp(t, "approval") == 0) {
        cJSON *id = cJSON_GetObjectItem(root, "id");
        cJSON *txt = cJSON_GetObjectItem(root, "text");
        if (cJSON_IsNumber(id)) {
            snprintf(s_approval_id, sizeof(s_approval_id), "%d", id->valueint);
            s_approval_pending = true;
        } else if (cJSON_IsString(id)) {
            strncpy(s_approval_id, id->valuestring, sizeof(s_approval_id) - 1);
            s_approval_pending = true;
        }
        ESP_LOGW(TAG, "需要授权(长按允许/短按拒绝): %s | id=%s",
                 cJSON_IsString(txt) ? txt->valuestring : "?", s_approval_id);
    } else if (strcmp(t, "tts_begin") == 0) {
        tts_stop();
        s_tts_active = true;
        ESP_LOGI(TAG, "开始播报");
    } else if (strcmp(t, "tts_chunk") == 0) {
        cJSON *d = cJSON_GetObjectItem(root, "data");
        if (!s_tts_active) {
            /* 已被用户中断：后续分块直接丢弃，否则播报会“复活” */
        } else if (cJSON_IsString(d)) {
            size_t cap = strlen(d->valuestring) * 3 / 4 + 4;
            uint8_t *buf = malloc(cap);
            if (buf) {
                size_t n = b64_decode(d->valuestring, buf, cap);
                if (n >= 2) {
                    tts_push((int16_t *)buf, n & ~(size_t)1);
                } else {
                    free(buf);
                }
            }
        }
    } else if (strcmp(t, "tts_end") == 0) {
        s_tts_active = false;
        ESP_LOGI(TAG, "播报数据接收完毕");
    } else if (strcmp(t, "tts_stop") == 0) {
        tts_stop();
        ESP_LOGI(TAG, "播报已停止");
} else if (strcmp(t, "asr_text") == 0) {
        cJSON *text = cJSON_GetObjectItem(root, "text");
        ESP_LOGI(TAG, "识别: %s", cJSON_IsString(text) ? text->valuestring : "");
    } else if (strcmp(t, "error") == 0) {
        cJSON *m = cJSON_GetObjectItem(root, "message");
        ESP_LOGE(TAG, "服务端报错: %s", cJSON_IsString(m) ? m->valuestring : "?");
    } else {
        ESP_LOGI(TAG, "服务端: %.100s", json);
    }
    cJSON_Delete(root);
}

/* ---------------- WebSocket ---------------- */
static void ws_event_handler(void *arg, esp_event_base_t base, int32_t event_id, void *event_data)
{
    esp_websocket_event_data_t *d = (esp_websocket_event_data_t *)event_data;
    switch (event_id) {
    case WEBSOCKET_EVENT_CONNECTED: {
        s_ws_connected = true;
        s_boot_waiting = false;
        ESP_LOGI(TAG, "WebSocket 已连接");
        if (s_has_status && s_oled) {
            oled_show(s_bmp_conn);
        }
        const char *hello = "{\"type\":\"hello\",\"from\":\"esp32\"}";
        esp_websocket_client_send_text(s_ws, hello, strlen(hello), portMAX_DELAY);
        break;
    }
    case WEBSOCKET_EVENT_DISCONNECTED:
        s_ws_connected = false;
        ESP_LOGW(TAG, "WebSocket 断开");
        if (s_has_status && s_oled) {
            oled_show(s_bmp_lost);
        }
        break;
    case WEBSOCKET_EVENT_DATA:
        if (d->op_code == 0x1 && d->data_len > 0) {
            if (s_rx_len + d->data_len < sizeof(s_rx) - 1) {
                memcpy(s_rx + s_rx_len, d->data_ptr, d->data_len);
                s_rx_len += d->data_len;
                s_rx[s_rx_len] = 0;
                /* 消息可能被拆成多帧，收到一段就尝试解析，成功即处理 */
                cJSON *probe = cJSON_Parse(s_rx);
                if (probe) {
                    cJSON_Delete(probe);
                    handle_server_json(s_rx);
                    s_rx_len = 0;
                    s_rx[0] = 0;
                } else if (s_rx_len > sizeof(s_rx) - 256) {
                    s_rx_len = 0;
                    s_rx[0] = 0;
                }
            } else {
                s_rx_len = 0;
                s_rx[0] = 0;
            }
        }
        break;
    default:
        break;
    }
}

static bool ws_start(void)
{
    char uri[64];
    snprintf(uri, sizeof(uri), "ws://%s:%d/", s_bridge_ip, WS_PORT_DEFAULT);
    esp_websocket_client_config_t cfg = {0};
    cfg.uri = uri;
    cfg.reconnect_timeout_ms = 3000;
    cfg.network_timeout_ms = 5000;
    s_ws = esp_websocket_client_init(&cfg);
    if (!s_ws) return false;
    esp_websocket_register_events(s_ws, WEBSOCKET_EVENT_ANY, ws_event_handler, NULL);
    ESP_LOGI(TAG, "连接 %s", uri);
    return esp_websocket_client_start(s_ws) == ESP_OK;
}

static bool discover_bridge(int attempt);

/* ---------------- 链路维护 ---------------- */

/* 未连接时每 10 秒重新发现；电脑地址变化时重建 WebSocket */
static void link_task(void *arg)
{
    char last_ip[32] = {0};
    while (1) {
        vTaskDelay(pdMS_TO_TICKS(2000));
        if (s_ws_connected) {
            strncpy(last_ip, s_bridge_ip, sizeof(last_ip) - 1);
            continue;
        }
        ESP_LOGW(TAG, "未连接，尝试重新发现电脑端");
        if (discover_bridge(0)) {
            bool same = (last_ip[0] && strcmp(last_ip, s_bridge_ip) == 0);
            if (s_ws == NULL) {
                ws_start();
            } else if (!same) {
                ESP_LOGW(TAG, "电脑地址变化，重建连接");
                esp_websocket_client_stop(s_ws);
                esp_websocket_client_destroy(s_ws);
                s_ws = NULL;
                ws_start();
            }
            strncpy(last_ip, s_bridge_ip, sizeof(last_ip) - 1);
        }
        vTaskDelay(pdMS_TO_TICKS(8000));
    }
}

/* ---------------- 发现 ---------------- */
static bool discover_bridge(int attempt)
{
    int sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
    if (sock < 0) return false;
    int bc = 1;
    setsockopt(sock, SOL_SOCKET, SO_BROADCAST, &bc, sizeof(bc));
    struct timeval tv = { .tv_sec = 2, .tv_usec = 0 };
    setsockopt(sock, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));

    struct sockaddr_in dst = {0};
    dst.sin_family = AF_INET;
    dst.sin_port = htons(DISCOVERY_PORT);
    dst.sin_addr.s_addr = htonl(INADDR_BROADCAST);

    ESP_LOGI(TAG, "第 %d 次广播发现电脑端 ...", attempt);
    sendto(sock, "DISCOVER", 8, 0, (struct sockaddr *)&dst, sizeof(dst));

    char buf[256] = {0};
    struct sockaddr_in from = {0};
    socklen_t fl = sizeof(from);
    int n = recvfrom(sock, buf, sizeof(buf) - 1, 0, (struct sockaddr *)&from, &fl);
    close(sock);
    if (n <= 0) return false;
    buf[n] = 0;
    strncpy(s_bridge_ip, inet_ntoa(from.sin_addr), sizeof(s_bridge_ip) - 1);
    ESP_LOGI(TAG, "发现电脑端: %s", s_bridge_ip);
    return true;
}

/* ---------------- Wi-Fi ---------------- */

/* 退避：1s → 2s → 4s → 8s → 10s（上限），但永不放弃 */
static int wifi_backoff_ms(int n)
{
    if (n <= 5) return 1000;
    if (n <= 10) return 2000;
    if (n <= 20) return 4000;
    if (n <= 30) return 8000;
    return 10000;
}

/* 独立任务重连，避免在事件回调里长时间睡眠阻塞其他事件 */
static void wifi_reconnect_task(void *arg)
{
    while (1) {
        ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
        int d = wifi_backoff_ms(s_retry);
        vTaskDelay(pdMS_TO_TICKS(d));
        esp_wifi_connect();
    }
}

static void wifi_event_handler(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_START) {
        esp_wifi_connect();
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        wifi_event_sta_disconnected_t *ev = (wifi_event_sta_disconnected_t *)data;
        if (s_retry < 9999) {
            s_retry++;
        }
        ESP_LOGW(TAG, "Wi-Fi 断开，原因码 %d，第 %d 次重连（%d ms 后，永不放弃）",
                 ev ? ev->reason : -1, s_retry, wifi_backoff_ms(s_retry));
        if (s_wifi_task) {
            xTaskNotifyGive(s_wifi_task);
        } else {
            esp_wifi_connect();
        }
    } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        ip_event_got_ip_t *ev = (ip_event_got_ip_t *)data;
        ESP_LOGI(TAG, "获取 IP: " IPSTR, IP2STR(&ev->ip_info.ip));
        s_retry = 0;
        xEventGroupSetBits(s_wifi_events, WIFI_CONNECTED_BIT);
    }
}

static void wifi_start(void)
{
    s_wifi_events = xEventGroupCreate();
    xTaskCreate(wifi_reconnect_task, "wifi_retry", 3072, NULL, 4, &s_wifi_task);
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_create_default_wifi_sta();
    wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&cfg));
    ESP_ERROR_CHECK(esp_event_handler_instance_register(WIFI_EVENT, ESP_EVENT_ANY_ID, &wifi_event_handler, NULL, NULL));
    ESP_ERROR_CHECK(esp_event_handler_instance_register(IP_EVENT, IP_EVENT_STA_GOT_IP, &wifi_event_handler, NULL, NULL));

    wifi_config_t wc = {0};
    strncpy((char *)wc.sta.ssid, WIFI_SSID, sizeof(wc.sta.ssid) - 1);
    strncpy((char *)wc.sta.password, WIFI_PASS, sizeof(wc.sta.password) - 1);
    wc.sta.threshold.authmode = WIFI_AUTH_WPA2_PSK;

    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &wc));
    ESP_ERROR_CHECK(esp_wifi_start());
    xEventGroupWaitBits(s_wifi_events, WIFI_CONNECTED_BIT | WIFI_FAILED_BIT, pdFALSE, pdFALSE, portMAX_DELAY);
}

/* ---------------- 串口输入 ---------------- */
static void uart_input_task(void *arg)
{
    char line[512];
    size_t len = 0;
    uint8_t ch;
    usb_serial_jtag_driver_config_t ucfg = {
        .rx_buffer_size = 1024,
        .tx_buffer_size = 256,
    };
    esp_err_t uerr = usb_serial_jtag_driver_install(&ucfg);
    if (uerr != ESP_OK) {
        ESP_LOGW(TAG, "USB 串口驱动安装返回 %d", uerr);
    }
    vTaskDelay(pdMS_TO_TICKS(100));
    ESP_LOGI(TAG, "串口输入就绪（回车发送）");
    while (1) {
        int n = usb_serial_jtag_read_bytes(&ch, 1, pdMS_TO_TICKS(100));
        if (n <= 0) continue;
        if (ch == '\r' || ch == '\n') {
            if (len == 0) continue;
            line[len] = 0;
            len = 0;
            if (!s_ws_connected) {
                ESP_LOGW(TAG, "WebSocket 未连接");
                continue;
            }
            cJSON *root = cJSON_CreateObject();
            cJSON_AddStringToObject(root, "type", "user_text");
            cJSON_AddStringToObject(root, "text", line);
            char *out = cJSON_PrintUnformatted(root);
            ESP_LOGI(TAG, "发送: %s", line);
            esp_websocket_client_send_text(s_ws, out, strlen(out), pdMS_TO_TICKS(3000));
            cJSON_free(out);
            cJSON_Delete(root);
        } else if (len < sizeof(line) - 1) {
            line[len++] = (char)ch;
        }
    }
}

/* ---------------- 主程序 ---------------- */
void app_main(void)
{
    esp_err_t ret = nvs_flash_init();
    if (ret == ESP_ERR_NVS_NO_FREE_PAGES || ret == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        ret = nvs_flash_init();
    }
    ESP_ERROR_CHECK(ret);

    ESP_LOGI(TAG, "启动 ESP32-S3 语音终端 v0.4");
    oled_init();
    oled_progress(0);
    mic_init();
    spk_init();
    wifi_start();

    xTaskCreate(uart_input_task, "uart_in", 4096, NULL, 5, NULL);
    xTaskCreate(talk_task, "talk", 8192, NULL, 6, NULL);
    xTaskCreate(scroll_task, "scroll", 4096, NULL, 3, NULL);
    xTaskCreate(spk_task, "spk", 4096, NULL, 3, NULL);

    /* 先试一次，之后由重连任务持续重试 */
    if (discover_bridge(0)) {
        ws_start();
    } else {
        ESP_LOGW(TAG, "暂时找不到电脑端，后台每 10 秒重试");
    }
    xTaskCreate(link_task, "link", 4096, NULL, 4, NULL);

    uint32_t tick = 0;
    while (1) {
        ESP_LOGI(TAG, "心跳 %" PRIu32 " ws=%d 内存=%" PRIu32, ++tick, s_ws_connected,
                 (uint32_t)esp_get_free_heap_size());
        vTaskDelay(pdMS_TO_TICKS(10000));
    }
}
