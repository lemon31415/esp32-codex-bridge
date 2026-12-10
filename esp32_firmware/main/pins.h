// 引脚定义：与实际接线一致（2026-12-02 确认）
#pragma once

// I2C（SSD1306 OLED 128x64，4 针）
#define PIN_I2C_SDA 8
#define PIN_I2C_SCL 9

// I2S 麦克风（INMP441，接收）
#define PIN_I2S_BCLK  4
#define PIN_I2S_LRCLK 5
#define PIN_I2S_DIN   6

// I2S 功放（MAX98357A，发送）
#define PIN_I2S_SPK_BCLK  15
#define PIN_I2S_SPK_LRCLK 16
#define PIN_I2S_SPK_DOUT  17

// 板载 BOOT 键，按下为低电平，用作"按住说话"
#define PIN_BTN_TALK 0
