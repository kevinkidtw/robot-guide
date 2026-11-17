/*
 * ============================================================================
 * 2026 全國 AI 智創機器人競賽（物資能源爭霸戰 & 風暴狙擊手）
 * 【發射與夾爪含全國賽自動化 — V7RC 手機藍牙控制版 v2.2 (.ino)】
 * ============================================================================
 * 適用硬體：鴻兔科技 TuBit V2 控制板 (ESP32) + MTC V3 麥克納姆輪底盤
 *           + 快拆機械手臂套件 (ATARM: S0, S7, S6) / 發射器套件 (PPGUN: S0, S1, S2)
 *           + SH1106G 128x64 I2C OLED 螢幕 (0x3C) + 手機 V7RC App（Game ADV 介面）
 *
 * 與 PS3 搖桿版（斷電記憶版 v2.2）的差別：
 *   1. 遙控改用手機 V7RC App 的 BLE 藍牙，不需要 PS3 搖桿，也不需要設定 MAC。
 *      藍牙名稱由晶片序號自動產生（例如 TUBIT-3F2A），開機與待命時顯示在 OLED。
 *   2. Game ADV 介面只有「左類比搖桿 + 右八向方向鍵」，按鍵配置重新分配（見下方佈局），
 *      手動操作的方向鍵與兔比積木 V7RC 版（夾爪V7RC初版.tb、發射V7RC優化版.tb）相同。
 *   3. 7 段自動化路徑、P1~P7 預設值、夾取時序完全沿用 PS3 版。
 *   4. NVS 記憶沿用同一個 namespace（tubit_v2）與鍵名 q1~q7、carType，
 *      與 PS3 .ino 版互換燒錄時，車種與 P1~P7 會保留。
 *
 * ══════════════ 手機 V7RC（Game ADV）通道 ══════════════
 *   通道1 ← 左搖桿 左右   1000–1500–2000（往右變大）
 *   通道2 ← 左搖桿 上下   1000–1500–2000（往上變大）
 *   通道3 ← 方向鍵 上下   只有 1000 / 1500 / 2000
 *   通道4 ← 方向鍵 左右   只有 1000 / 1500 / 2000
 *   封包格式 SRT + 4 個 4 位數 + #，每秒約 33 包。
 *
 * ══════════════ 操作佈局 ══════════════
 *  【A 車：夾爪車】
 *   待命調參（模式 0，底盤鎖住）：
 *     方向鍵 ← →     切換 P1~P7
 *     方向鍵 ↑ ↓     目前參數 +1 / -1（按住連續加減）
 *     方向鍵 ↗ ↘     目前參數 +2 / -2
 *     方向鍵 ↖ 按住 2 秒   P1~P7 全部還原預設值
 *     左搖桿 往上推到底 1 秒 → 放開 → 開始自動化
 *     左搖桿 往下推到底 1 秒 → 放開 → 進入手動控制
 *   自動化執行中（模式 1）：
 *     推搖桿或按任何方向鍵 → 緊急中止，回到待命（每一段移動結束時檢查）
 *   自動化完成（模式 2，底盤鎖住）：
 *     左搖桿 往下推到底 1 秒 → 放開 → 進入手動控制
 *   手動控制（模式 3）：
 *     左搖桿         前後 + 左右平移（類比）
 *     方向鍵 ← →     原地左轉 / 右轉（固定慢速，方便對位）
 *     方向鍵 ↑ ↓     手臂抬升 / 下降
 *     方向鍵 ↗ ↖     夾爪 張開 / 夾緊
 *     方向鍵 ↙ ↘     手臂 左轉 / 右轉
 *   模式 2、3 回到待命：長按主控板 A 1 秒
 *
 *  【B 車：發射車】
 *     左搖桿         前後 + 左右平移（類比）
 *     方向鍵 ← →     原地左轉 / 右轉（固定慢速）
 *     方向鍵 ↑ ↓     仰角 +1 / -1 格（每格 3°）
 *     方向鍵 ↖       全速後退
 *     方向鍵 ↗ 按住 0.3 秒   發射
 *     方向鍵 ↙ ↘     砲台 左轉 / 右轉
 *
 *  【主控板按鍵】
 *     A 車待命時單按 B → 切換成發射車；發射車長按 A 1 秒 → 切回夾爪車
 *
 *  【安全設計】
 *     手機斷線、鎖螢幕，或 0.3 秒沒收到封包 → 底盤立刻停車。
 *     一台車同時只能被一支手機連上，開機後請立刻用自己的手機連線。
 *
 *  【燒錄】鴻兔線上 Arduino IDE（https://tubitblock.trgreat.com/arduino-ide.html）
 *     Board 選 ESP32 Dev Module，V7RC_BT 函式庫已內建在鴻兔伺服器。
 * ============================================================================
 */

#include <Arduino.h>
#include <TuBitCore.h>
#include <Wire.h>
#include <V7RC_BT.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SH110X.h>
#include <TuMTC_V3.h>
#include <ATARM.h>
#include <PPGUN.h>
#include <Preferences.h>

// --- V7RC_BT 函式庫內部的連線狀態（用來做 0.3 秒斷線停車） ---
extern bool btConnected;
extern unsigned long lastReceiveTime;

// --- 硬體物件宣告 ---
TuBitCore tubit;
TuMTC mtc(tubit);
Adafruit_SH1106G display(128, 64, &Wire);
Preferences prefs;
V7RC_BT v7rc;

// --- 手機操控手感（老師可依需要調整） ---
const int PHONE_TIMEOUT_MS = 300;   // 超過這麼久沒收到封包 → 視為斷線、停車
const int STICK_DEADZONE   = 8;     // 搖桿死區（±100 尺度），手放開車子微動就調大
const int DPAD_THRESHOLD   = 50;    // 通道 3、4 超過這個量才算按下（±100 尺度）
const int STICK_MAX        = 250;   // 搖桿推到底的速度（與兔比積木 V7RC 版相同；PS3 版約 127，想慢一點就調小）
const int TURN_SPEED       = 50;    // 方向鍵 ← → 原地轉的速度（與發射V7RC優化版.tb 相同）
const int HOLD_MS          = 1000;  // 搖桿推到底要維持多久才算指令
const int RESET_HOLD_MS    = 2000;  // ↖ 按住多久才還原 P1~P7
const int FIRE_HOLD_MS     = 300;   // ↗ 按住多久才發射（防止斜角誤觸）

// --- 方向鍵方向碼 ---
enum DpadDir { D_NONE, D_UP, D_DOWN, D_LEFT, D_RIGHT, D_UPLEFT, D_UPRIGHT, D_DOWNLEFT, D_DOWNRIGHT };

// --- 手機輸入（每圈 loop 由 readPhone() 更新） ---
bool phoneOk = false;   // 已連線且 0.3 秒內有收到封包
int chX = 0;            // 左搖桿 左右（-100 ~ 100，右正）
int chY = 0;            // 左搖桿 上下（-100 ~ 100，上正）
int chV = 0;            // 方向鍵 上下（-100 / 0 / 100）
int chH = 0;            // 方向鍵 左右（-100 / 0 / 100）
DpadDir dpad = D_NONE;
char bleName[16] = "TUBIT";

// --- 狀態與參數變數 (與 PS3 版英文變數命名對齊) ---
int carType = 0;        // 0 = 夾爪車 (A:CLAW), 1 = 發射車 (B:GUN)
int mode = 0;           // 0 = 待命與調參, 1 = 自動化執行中, 2 = 自動化完成鎖輪, 3 = 手動控制
int paramIdx = 1;       // 目前顯示/調整的路徑參數編號 (1 ~ 7)
int refreshOled = 1;    // OLED 畫面刷新旗標
int gunAngle = 0;       // 發射車仰角步數顯示
int abortAuto = 0;      // 自動化緊急中止旗標 (0 = 正常, 1 = 已中止)
bool lastPhoneOk = false;

// --- 全國賽 7 段自動化路徑參數 (單位: cm，以車子方向為準的正數距離) ---
// P1 前進、P2 左移、P3 前進到齒輪前 6 cm、P4 右移、P5 前進、P6 右移、P7 前進到佔領台前
const int DEFAULT_P[8] = {0, 68, 19, 28, 24, 9, 43, 59};
int p1 = 68, p2 = 19, p3 = 28, p4 = 24, p5 = 9, p6 = 43, p7 = 59;

const char* PARAM_LABELS[8] = {
    "",
    "A:CLAW 1.FWD",
    "A:CLAW 2.LEFT",
    "A:CLAW 3.FWD-GEAR",
    "A:CLAW 4.RIGHT",
    "A:CLAW 5.FWD",
    "A:CLAW 6.RIGHT",
    "A:CLAW 7.FWD-PLAT"
};

// ============================================================================
// 輔助函式：參數陣列存取、OLED 顯示與 NVS 讀寫
// ============================================================================
int getParam(int idx) {
    switch (idx) {
        case 1: return p1;
        case 2: return p2;
        case 3: return p3;
        case 4: return p4;
        case 5: return p5;
        case 6: return p6;
        case 7: return p7;
        default: return 0;
    }
}

void setParam(int idx, int val) {
    switch (idx) {
        case 1: p1 = val; break;
        case 2: p2 = val; break;
        case 3: p3 = val; break;
        case 4: p4 = val; break;
        case 5: p5 = val; break;
        case 6: p6 = val; break;
        case 7: p7 = val; break;
    }
}

// 第一行（y=4）顯示手機連線狀態，第二、三行與 PS3 版位置相同
void showOledWithStatus(const char* line1, const char* line2, int x1 = 4, int y1 = 22, int x2 = 4, int y2 = 50) {
    display.clearDisplay();
    display.setFont();
    display.setTextSize(1);
    display.setTextColor(SH110X_WHITE);
    display.setCursor(4, 4);
    if (phoneOk) {
        display.print("PHONE OK");
    } else {
        display.print("BLE:");
        display.print(bleName);
    }
    display.setCursor(x1, y1);
    display.print(line1);
    display.setCursor(x2, y2);
    display.print(line2);
    display.display();
}

void showOled2Lines(const char* line1, const char* line2, int x1 = 4, int y1 = 22, int x2 = 4, int y2 = 50) {
    showOledWithStatus(line1, line2, x1, y1, x2, y2);
}

void showOledLabelAndInt(const char* line1, int val, int x1 = 4, int y1 = 22, int x2 = 48, int y2 = 50) {
    char buf[16];
    snprintf(buf, sizeof(buf), "%d", val);
    showOled2Lines(line1, buf, x1, y1, x2, y2);
}

void showGunScreen() {
    showOledLabelAndInt("B:GUN ANGLE", gunAngle, 12, 22, 52, 50);
}

void loadFromNVS() {
    prefs.begin("tubit_v2", true);
    carType = prefs.getInt("carType", 0);
    if (carType < 0 || carType > 1) carType = 0;

    p1 = prefs.getInt("q1", DEFAULT_P[1]);
    p2 = prefs.getInt("q2", DEFAULT_P[2]);
    p3 = prefs.getInt("q3", DEFAULT_P[3]);
    p4 = prefs.getInt("q4", DEFAULT_P[4]);
    p5 = prefs.getInt("q5", DEFAULT_P[5]);
    p6 = prefs.getInt("q6", DEFAULT_P[6]);
    p7 = prefs.getInt("q7", DEFAULT_P[7]);
    for (int i = 1; i <= 7; i++) {
        int v = getParam(i);
        if (v < -120 || v > 120) setParam(i, DEFAULT_P[i]);
    }
    prefs.end();
}

// 只在「離開模式 0」（開始自動化或進手動）以及「切換車種」時寫入
void saveParamsToNVS() {
    prefs.begin("tubit_v2", false);
    prefs.putInt("q1", p1);
    prefs.putInt("q2", p2);
    prefs.putInt("q3", p3);
    prefs.putInt("q4", p4);
    prefs.putInt("q5", p5);
    prefs.putInt("q6", p6);
    prefs.putInt("q7", p7);
    prefs.end();
}

void saveCarTypeToNVS() {
    prefs.begin("tubit_v2", false);
    prefs.putInt("carType", carType);
    prefs.end();
}

void initClawHardware() {
    ATARM_INIT(S0, S7, S6);
    ATARM_SetClawRange(80, 150);
    ATARM_SetLiftRange(0, 65);
    ATARM_SetPanRange(55, 125);
}

void initGunHardware() {
    PPGUN_INIT(S0, S1, S2);
}

// ============================================================================
// 主控板按鍵「一次按壓完整結算」共用函式
// 回傳值：0 = 無按鍵, 1 = 單按 A, 2 = 單按 B, 3 = 同時按 A+B
// holdTicks：按住期間經過的 20ms 週期數 (50 ticks = 1.0s)
// ============================================================================
int settleMainboardButtonPress(int &holdTicks) {
    holdTicks = 0;
    if (!tubit.readButton(Button_A) && !tubit.readButton(Button_B)) {
        return 0;
    }
    mtc.driveVectorOpen(0, 0, 0); // 按鍵按下瞬間先煞停底盤
    bool seenA = false;
    bool seenB = false;
    while (tubit.readButton(Button_A) || tubit.readButton(Button_B)) {
        if (tubit.readButton(Button_A)) seenA = true;
        if (tubit.readButton(Button_B)) seenB = true;
        holdTicks++;
        delay(20);
    }
    if (seenA && seenB) return 3;
    if (seenA) return 1;
    return 2;
}

// ============================================================================
// 手機 V7RC 輸入
// ============================================================================
// 藍牙名稱：TUBIT- 加晶片序號後 4 碼，每塊板子不同，現場不會撞名
void makeBleName() {
    uint64_t chip = ESP.getEfuseMac();
    uint16_t tail = (uint16_t)((chip >> 32) & 0xFFFF);
    snprintf(bleName, sizeof(bleName), "TUBIT-%04X", tail);
}

// 把 1000~2000 的 4 位數轉成 -100 ~ 100；不是數字回傳 false
bool parseChannel(const char* s, int &out) {
    int v = 0;
    for (int i = 0; i < 4; i++) {
        if (s[i] < '0' || s[i] > '9') return false;
        v = v * 10 + (s[i] - '0');
    }
    v = constrain(v, 1000, 2000);
    out = (v - 1500) / 5;
    return true;
}

DpadDir decodeDpad(int v, int h) {
    bool up    = v >  DPAD_THRESHOLD;
    bool down  = v < -DPAD_THRESHOLD;
    bool right = h >  DPAD_THRESHOLD;
    bool left  = h < -DPAD_THRESHOLD;
    if (up && right)   return D_UPRIGHT;
    if (up && left)    return D_UPLEFT;
    if (down && right) return D_DOWNRIGHT;
    if (down && left)  return D_DOWNLEFT;
    if (up)    return D_UP;
    if (down)  return D_DOWN;
    if (right) return D_RIGHT;
    if (left)  return D_LEFT;
    return D_NONE;
}

// 每圈呼叫一次：更新 phoneOk 與四個通道。封包不完整時沿用上一包的值
void readPhone() {
    v7rc.loopBLE();
    unsigned long last = lastReceiveTime;   // 先讀封包時間再讀 millis，避免相減變負
    unsigned long now = millis();
    phoneOk = btConnected && (now - last <= (unsigned long)PHONE_TIMEOUT_MS);

    if (phoneOk) {
        String pkt = v7rc.readdata();
        // SRT（Game ADV、坦克）與 SRV（車輛）格式相同：前綴 3 碼 + 4 個 4 位數
        if (pkt.length() >= 19 && (pkt.startsWith("SRT") || pkt.startsWith("SRV"))) {
            const char* s = pkt.c_str();
            int x, y, v, h;
            if (parseChannel(s + 3, x) && parseChannel(s + 7, y) &&
                parseChannel(s + 11, v) && parseChannel(s + 15, h)) {
                chX = x; chY = y; chV = v; chH = h;
            }
        }
    }
    if (!phoneOk) {
        chX = 0; chY = 0; chV = 0; chH = 0;
    }
    dpad = decodeDpad(chV, chH);

    if (phoneOk != lastPhoneOk) {   // 連線狀態改變 → 重畫第一行
        lastPhoneOk = phoneOk;
        refreshOled = 1;
    }
}

// 搖桿死區 + 換算成底盤速度（推到底 ±STICK_MAX）
int stickToDrive(int v) {
    int a = abs(v);
    if (a < STICK_DEADZONE) return 0;
    int out = (a - STICK_DEADZONE) * STICK_MAX / (100 - STICK_DEADZONE);
    return (v > 0) ? out : -out;
}

// 手機上有沒有任何輸入（中止自動化用）
bool phoneAnyInput() {
    return phoneOk && (abs(chX) > 50 || abs(chY) > 50 || dpad != D_NONE);
}

// 等搖桿與方向鍵都放開（手機斷線也算放開）
void waitPhoneRelease() {
    do {
        delay(50);
        readPhone();
    } while (phoneOk && (abs(chX) > 20 || abs(chY) > 20 || dpad != D_NONE));
}

// 計時「同一個狀態連續維持多久」：active 為 false 時歸零
bool heldFor(bool active, unsigned long &since, unsigned long ms) {
    if (!active) {
        since = 0;
        return false;
    }
    if (since == 0) since = millis();
    return (millis() - since >= ms);
}

// ============================================================================
// 全國賽 7 段自動化執行流程 (每段間檢查手機輸入緊急中止)
// ============================================================================
bool checkAutoAbort() {
    readPhone();
    if (phoneAnyInput()) {
        mtc.driveVectorOpen(0, 0, 0);
        abortAuto = 1;
        mode = 0; // 中止後回模式 0（底盤鎖住、P1~P7 保留）
        showOled2Lines("AUTO ABORT", "READY AGAIN", 16, 22, 16, 50);
        delay(1000);
        refreshOled = 1;
        waitPhoneRelease();
        return true;
    }
    return (abortAuto != 0);
}

void runNationalCompetitionAuto() {
    mode = 1;
    abortAuto = 0;
    showOled2Lines("A:CLAW AUTO", "RUNNING...", 12, 22, 16, 50);

    // 1. 預備姿態
    ATARM_PanSet(90, 0.5);
    ATARM_LiftSet(30, 0.8);
    ATARM_ClawCtrl(false, 0.8);

    // 2. 前半場：P1 前進 -> P2 左移 -> P3 前進到齒輪前 6 cm
    //    MTC +X 是車子右手邊，左移要送負值
    if (!checkAutoAbort()) mtc.moveSCurve(0,   p1, 0, 1000, 800, -800, 0, 0);
    if (!checkAutoAbort()) mtc.moveSCurve(-p2, 0,  0, 800,  600, -600, 0, 0);
    if (!checkAutoAbort()) mtc.moveSCurve(0,   p3, 0, 1000, 800, -800, 0, 0);

    // 3. 夾取齒輪：先降手臂，再慢速前進 6 cm 套住齒輪後夾緊
    if (!checkAutoAbort()) {
        ATARM_LiftSet(10, 0.8);
        mtc.moveSCurve(0, 6, 0, 400, 400, -400, 0, 0);
        // 夾緊花 1 秒慢慢夾、再等 1 秒確定夾穩，抬升也花 1 秒
        // （ATARM 的秒數參數是 int，0.5、0.8 會被截成 0＝瞬間轉到定位、不等待）
        ATARM_ClawCtrl(true, 1);
        delay(1000);
        ATARM_LiftSet(65, 1);
    }

    // 4. 後半場：P4 右移 -> P5 前進 -> P6 右移 -> P7 前進到佔領台前（夾著齒輪降速）
    if (!checkAutoAbort()) mtc.moveSCurve(p4, 0,  0, 800,  600, -600, 0, 0);
    if (!checkAutoAbort()) mtc.moveSCurve(0,  p5, 0, 800,  600, -600, 0, 0);
    if (!checkAutoAbort()) mtc.moveSCurve(p6, 0,  0, 800,  600, -600, 0, 0);
    if (!checkAutoAbort()) mtc.moveSCurve(0,  p7, 0, 1000, 600, -600, 0, 0);

    // 5. 輕放齒輪於 8cm 高觸發台並慢速後退 15cm
    if (!checkAutoAbort()) {
        ATARM_LiftSet(45, 0.5);
        ATARM_ClawCtrl(false, 0.8);
        delay(200);
        ATARM_LiftSet(65, 0.5);
        mtc.moveSCurve(0, -15, 0, 800, 500, -500, 0, 0);
        mtc.driveVectorOpen(0, 0, 0);
        mode = 2;
        showOled2Lines("AUTO DONE!", "DOWN 1s:MANUAL", 16, 22, 8, 50);
    }
}

// ============================================================================
// 夾爪車：模式 0 待命調參
// ============================================================================
unsigned long stickUpSince = 0;
unsigned long stickDownSince = 0;
unsigned long resetSince = 0;
DpadDir tuneDir = D_NONE;          // 目前穩定的方向
unsigned long tuneDirSince = 0;    // 這個方向從什麼時候開始
unsigned long tuneNextRepeat = 0;  // 按住時下一次連續加減的時間
bool tuneActed = false;            // 這次按下是否已經動作過

// 方向鍵要穩定 80ms 才動作，避免按斜角時先經過 ↑ 或 → 多加一次
void handleTuneDpad() {
    unsigned long now = millis();
    if (dpad != tuneDir) {
        tuneDir = dpad;
        tuneDirSince = now;
        tuneActed = false;
        return;
    }
    if (tuneDir == D_NONE || tuneDir == D_UPLEFT || tuneDir == D_DOWNLEFT) return;
    if (now - tuneDirSince < 80) return;

    bool canRepeat = (tuneDir == D_UP || tuneDir == D_DOWN || tuneDir == D_UPRIGHT || tuneDir == D_DOWNRIGHT);
    if (tuneActed && !(canRepeat && now >= tuneNextRepeat)) return;

    switch (tuneDir) {
        case D_RIGHT:     paramIdx = (paramIdx == 7) ? 1 : (paramIdx + 1); break;
        case D_LEFT:      paramIdx = (paramIdx == 1) ? 7 : (paramIdx - 1); break;
        case D_UP:        setParam(paramIdx, getParam(paramIdx) + 1); break;
        case D_DOWN:      setParam(paramIdx, getParam(paramIdx) - 1); break;
        case D_UPRIGHT:   setParam(paramIdx, getParam(paramIdx) + 2); break;
        case D_DOWNRIGHT: setParam(paramIdx, getParam(paramIdx) - 2); break;
        default: break;
    }
    tuneNextRepeat = now + (tuneActed ? 200 : 500);   // 按住 0.5 秒後每 0.2 秒連續加減
    tuneActed = true;
    refreshOled = 1;
}

void clawMode0() {
    mtc.driveVectorOpen(0, 0, 0);
    if (!phoneOk) {   // 斷線時計時全部歸零，重連後不會沿用舊的按住時間
        stickUpSince = 0;
        stickDownSince = 0;
        resetSince = 0;
        return;
    }

    handleTuneDpad();

    // ↖ 按住 2 秒：P1~P7 全部還原預設值
    if (heldFor(dpad == D_UPLEFT, resetSince, RESET_HOLD_MS)) {
        for (int i = 1; i <= 7; i++) setParam(i, DEFAULT_P[i]);
        showOled2Lines("PARAM RESET", "RESET!", 12, 22, 40, 50);
        delay(500);
        waitPhoneRelease();
        resetSince = 0;
        refreshOled = 1;
    }

    // 搖桿往上推到底 1 秒 → 放開後開始自動化
    if (heldFor(chY > 80, stickUpSince, HOLD_MS)) {
        stickUpSince = 0;
        showOled2Lines("A:CLAW AUTO", "RELEASE = GO", 12, 22, 16, 50);
        waitPhoneRelease();
        if (phoneOk) {
            saveParamsToNVS();
            runNationalCompetitionAuto();
        } else {
            refreshOled = 1;   // 等放開時手機斷線 → 取消
        }
        return;
    }

    // 搖桿往下推到底 1 秒 → 放開後進入手動（先放開，車子才不會一進手動就倒退）
    if (heldFor(chY < -80, stickDownSince, HOLD_MS)) {
        stickDownSince = 0;
        saveParamsToNVS();
        showOled2Lines("A:CLAW MODE", "MANUAL", 12, 22, 32, 50);
        waitPhoneRelease();
        mode = 3;
    }
}

// ============================================================================
// 夾爪車：模式 3 手動控制
// ============================================================================
void clawManual() {
    if (!phoneOk) {
        mtc.driveVectorOpen(0, 0, 0);
        return;
    }
    int turn = 0;
    if (dpad == D_LEFT)  turn = -TURN_SPEED;
    if (dpad == D_RIGHT) turn = TURN_SPEED;
    mtc.driveVectorOpen(stickToDrive(chX), stickToDrive(chY), turn);

    if (dpad == D_UP)        ATARM_LiftAdd(0.1);
    if (dpad == D_DOWN)      ATARM_LiftAdd(-0.1);
    if (dpad == D_UPRIGHT)   ATARM_ClawCtrl(false, 0.5);
    if (dpad == D_UPLEFT)    ATARM_ClawCtrl(true, 0.5);
    if (dpad == D_DOWNLEFT)  ATARM_PanAdd(0.1);
    if (dpad == D_DOWNRIGHT) ATARM_PanAdd(-0.1);
}

// ============================================================================
// 發射車
// ============================================================================
unsigned long fireSince = 0;
unsigned long gunNextStep = 0;

void gunControl() {
    if (!phoneOk) {
        mtc.driveVectorOpen(0, 0, 0);
        fireSince = 0;
        return;
    }
    int turn = 0;
    if (dpad == D_LEFT)  turn = -TURN_SPEED;
    if (dpad == D_RIGHT) turn = TURN_SPEED;
    mtc.driveVectorOpen(stickToDrive(chX), stickToDrive(chY), turn);

    // 仰角：按住每 0.3 秒一格（與 PS3 版相同節奏）
    unsigned long now = millis();
    if ((dpad == D_UP || dpad == D_DOWN) && now >= gunNextStep) {
        int step = (dpad == D_UP) ? 1 : -1;
        gunAngle += step;
        PPGUN_HeadAdd(3 * step);
        showGunScreen();
        gunNextStep = now + 300;
    }
    if (dpad == D_UPLEFT)    mtc.angleToXY(-90, 255);   // 全速後退（PS3 版的 L2）
    if (dpad == D_DOWNLEFT)  PPGUN_PanAdd(0.1);
    if (dpad == D_DOWNRIGHT) PPGUN_PanAdd(-0.1);

    // ↗ 按住 0.3 秒才發射，發射後要放開才能再發
    if (heldFor(dpad == D_UPRIGHT, fireSince, FIRE_HOLD_MS)) {
        mtc.driveVectorOpen(0, 0, 0);
        PPGUN_launch();
        waitPhoneRelease();
        fireSince = 0;
    }
}

// ============================================================================
// Arduino Setup & Loop
// ============================================================================
void setup() {
    tubit.init();
    display.begin(0x3C, true);

    // 讀取 NVS 記憶之車種與 P1~P7
    loadFromNVS();

    // 開機只初始化記憶中的那一組機構，避免同時佔用 S0
    if (carType == 0) {
        initClawHardware();
    } else {
        initGunHardware();
    }

    // 啟動 BLE，開機顯示 2 秒藍牙名稱，請寫在車身貼紙上
    makeBleName();
    v7rc.setupBLE(bleName);
    showOled2Lines("V7RC BLE NAME", bleName, 4, 22, 4, 50);
    delay(2000);

    refreshOled = 1;
}

void loop() {
    readPhone();

    // --- 1. 主控板按鍵處理 ---
    if (tubit.readButton(Button_A) || tubit.readButton(Button_B)) {
        int holdTicks = 0;
        int btnRes = settleMainboardButtonPress(holdTicks);

        if (carType == 0 && mode == 0) {
            if (btnRes == 1) {
                // 單按 A：重新初始化夾爪車
                carType = 0;
                saveCarTypeToNVS();
                saveParamsToNVS();
                initClawHardware();
                refreshOled = 1;
            } else if (btnRes == 2) {
                // 單按 B：切換為發射車
                carType = 1;
                gunAngle = 0;
                saveCarTypeToNVS();
                saveParamsToNVS();
                initGunHardware();
                refreshOled = 1;
            }
        } else if (carType == 0 && (mode == 2 || mode == 3)) {
            // 長按 A 1 秒：回到待命調參
            if (btnRes == 1 && holdTicks >= 50) {
                mode = 0;
                refreshOled = 1;
            }
        } else if (carType == 1) {
            // 發射車長按 A 1 秒：切回夾爪車
            if (btnRes == 1 && holdTicks >= 50) {
                carType = 0;
                mode = 0;
                saveCarTypeToNVS();
                initClawHardware();
                refreshOled = 1;
            }
        }
    }

    // --- 2. A車：夾爪與全國賽自動化模式 (carType == 0) ---
    if (carType == 0) {
        if (refreshOled == 1) {
            if (mode == 0) {
                showOledLabelAndInt(PARAM_LABELS[paramIdx], getParam(paramIdx), 4, 22, 48, 50);
            } else if (mode == 2) {
                showOled2Lines("AUTO DONE!", "DOWN 1s:MANUAL", 16, 22, 8, 50);
            } else if (mode == 3) {
                showOled2Lines("A:CLAW MODE", "MANUAL", 12, 22, 32, 50);
            }
            refreshOled = 0;
        }

        if (mode == 0) {
            clawMode0();
        } else if (mode == 2) {
            // 自動化完成：底盤鎖住，搖桿往下推到底 1 秒 → 放開後進入手動
            mtc.driveVectorOpen(0, 0, 0);
            if (heldFor(phoneOk && chY < -80, stickDownSince, HOLD_MS)) {
                stickDownSince = 0;
                showOled2Lines("A:CLAW MODE", "MANUAL", 12, 22, 32, 50);
                waitPhoneRelease();
                mode = 3;
            }
        } else if (mode == 3) {
            clawManual();
        }
    }
    // --- 3. B車：發射車模式 (carType == 1) ---
    else {
        if (refreshOled == 1) {
            showGunScreen();
            refreshOled = 0;
        }
        gunControl();
    }
}
