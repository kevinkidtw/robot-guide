/*
 * ============================================================================
 * 2026 全國 AI 智創機器人競賽（物資能源爭霸戰 & 風暴狙擊手）
 * 【發射與夾爪含全國賽自動化 — ESP32 NVS 斷電記憶完整版 v2.2 (.ino)】
 * ============================================================================
 * 適用硬體：鴻兔科技 TuBit V2 控制板 (ESP32) + MTC V3 麥克納姆輪底盤
 *           + 快拆機械手臂套件 (ATARM: S0, S7, S6) / 發射器套件 (PPGUN: S0, S1, S2)
 *           + SH1106G 128x64 I2C OLED 螢幕 (0x3C) + PS3 藍牙搖桿
 * v2.2 路徑修正（PS3 MAC 配對、A/B 車種切換、中止流程沿用 v2.1 不變）：
 *   1. MTC 座標以車頭為準：+Y = 車頭前方、+X = 車子右手邊。P1~P7 改為「以車子方向為準的正數距離」：
 *      P1/P3/P5/P7 前進，P2 左移（送出 X = -P2），P4/P6 右移。
 *   2. 擺車：車尾貼後牆，車身靠場中那一側（車子左側）距出發區界線內側 1 cm；走中央通道。
 *   3. P3 停在齒輪前 6 cm → 手臂降到 10° → 慢速前進 6 cm 套住齒輪 → 夾緊。
 *   4. 橫移與夾著齒輪的段落降速（VM 800、A 600）。
 *   5. NVS 參數鍵名改為 q1~q7，舊版存的 p1~p7 不再讀取，第一次開機自動改用 v2.2 預設值。
 *   6. 發射車 L1 改為定速左移、R1 改為定速右移。
 *   7. 夾緊花 1 秒、夾緊後等 1 秒才抬升，抬升花 1 秒，確保齒輪夾穩。
 * ============================================================================
 */

#include <Arduino.h>
#include <TuBitCore.h>
#include <Wire.h>
#include <Ps3Controller.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SH110X.h>
#include <TuMTC_V3.h>
#include <ATARM.h>
#include <PPGUN.h>
#include <Preferences.h>

// --- 硬體物件宣告 (與 TuBitBlock 生成碼一致) ---
TuBitCore tubit;
TuMTC mtc(tubit);
Adafruit_SH1106G display(128, 64, &Wire);
Preferences prefs;

// --- 狀態與參數變數 (與 .tb 版英文變數命名對齊) ---
int carType = 0;        // 0 = 夾爪車 (A:CLAW), 1 = 發射車 (B:GUN)
int mode = 0;           // 0 = 待命與調參, 1 = 自動化執行中, 2 = 自動化完成鎖輪, 3 = 手動控制
int paramIdx = 1;       // 目前顯示/調整的路徑參數編號 (1 ~ 7)
int refreshOled = 1;    // OLED 畫面刷新旗標
int gunAngle = 0;       // 發射車仰角步數顯示
bool gunBtnLock = false;
int abortAuto = 0;      // 自動化緊急中止旗標 (0 = 正常, 1 = 已中止)

// --- 全國賽 7 段自動化路徑參數 (單位: cm，以車子方向為準的正數距離) ---
// v2.2 修正 1：P1 前進、P2 左移、P3 前進到齒輪前 6 cm、P4 右移、P5 前進、P6 右移、P7 前進到佔領台前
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

// --- PS3 搖桿 MAC 位址後三組 (十位數與個位數 0~9，預設 01:45:63) ---
int mac4t = 0, mac4o = 1;
int mac5t = 4, mac5o = 5;
int mac6t = 6, mac6o = 3;
char ps3MacStr[20] = "20:00:00:01:45:63";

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

void updateMacString() {
    snprintf(ps3MacStr, sizeof(ps3MacStr), "20:00:00:%d%d:%d%d:%d%d",
             mac4t, mac4o, mac5t, mac5o, mac6t, mac6o);
}

void showOled2Lines(const char* line1, const char* line2, int x1 = 4, int y1 = 22, int x2 = 4, int y2 = 50) {
    display.clearDisplay();
    display.setFont();
    display.setTextSize(1);
    display.setTextColor(SH110X_WHITE);
    display.setCursor(x1, y1);
    display.print(line1);
    display.setCursor(x2, y2);
    display.print(line2);
    display.display();
}

void showOledLabelAndInt(const char* line1, int val, int x1 = 4, int y1 = 22, int x2 = 48, int y2 = 50) {
    char buf[16];
    snprintf(buf, sizeof(buf), "%d", val);
    showOled2Lines(line1, buf, x1, y1, x2, y2);
}

void loadFromNVS() {
    prefs.begin("tubit_v2", true);
    carType = prefs.getInt("carType", 0);
    if (carType < 0 || carType > 1) carType = 0;

    // v2.2 修正 5：鍵名改為 q1~q7，v2.1 以前存的 p1~p7（舊座標意義）不再讀取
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

    mac4t = prefs.getInt("mac4t", 0);
    mac4o = prefs.getInt("mac4o", 1);
    mac5t = prefs.getInt("mac5t", 4);
    mac5o = prefs.getInt("mac5o", 5);
    mac6t = prefs.getInt("mac6t", 6);
    mac6o = prefs.getInt("mac6o", 3);
    if (mac4t < 0 || mac4t > 9 || mac4o < 0 || mac4o > 9 ||
        mac5t < 0 || mac5t > 9 || mac5o < 0 || mac5o > 9 ||
        mac6t < 0 || mac6t > 9 || mac6o < 0 || mac6o > 9) {
        mac4t = 0; mac4o = 1;
        mac5t = 4; mac5o = 5;
        mac6t = 6; mac6o = 3;
    }
    prefs.end();
    updateMacString();
}

// v2 修正 D：只在「離開模式 0」（按 START 或 SELECT+R1 進手動）以及「切換車種」時寫入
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

void saveMacToNVS() {
    prefs.begin("tubit_v2", false);
    prefs.putInt("mac4t", mac4t);
    prefs.putInt("mac4o", mac4o);
    prefs.putInt("mac5t", mac5t);
    prefs.putInt("mac5o", mac5o);
    prefs.putInt("mac6t", mac6t);
    prefs.putInt("mac6o", mac6o);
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
// v2 修正 A：主控板按鍵「一次按壓完整結算」共用函式
// 回傳值：0 = 無按鍵, 1 = 單按 A, 2 = 單按 B, 3 = 同時按 A+B
// holdTicks：按住期間經過的 20ms 週期數 (50 ticks = 1.0s, 75 ticks = 1.5s)
// ============================================================================
int settleMainboardButtonPress(int &holdTicks) {
    holdTicks = 0;
    if (!tubit.readButton(Button_A) && !tubit.readButton(Button_B)) {
        return 0;
    }
    mtc.driveVectorOpen(0, 0, 0); // v2.1 修正 3：主控板按鍵按下瞬間先煞停底盤，防長按結算期間失控滑行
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
// v2 修正 C：PS3 搖桿 MAC 後三組配對精靈 (含 30 秒逾時取消 + 存檔後 ESP.restart())
// ============================================================================
void runPs3MacPairingWizard() {
    mtc.driveVectorOpen(0, 0, 0);

    // 備份進入前的 MAC，供 30 秒逾時取消時恢復
    int bak4t = mac4t, bak4o = mac4o;
    int bak5t = mac5t, bak5o = mac5o;
    int bak6t = mac6t, bak6o = mac6o;

    // 歸零為 00:00:00 方便從 0 計數
    mac4t = 0; mac4o = 0;
    mac5t = 0; mac5o = 0;
    mac6t = 0; mac6o = 0;

    const char* groupTitles[3] = {
        "MAC G4(A+1 B+10)",
        "MAC G5(A+1 B+10)",
        "MAC G6(A+1 B+10)"
    };
    int* tensPtr[3] = {&mac4t, &mac5t, &mac6t};
    int* onesPtr[3] = {&mac4o, &mac5o, &mac6o};

    bool cancelled = false;
    for (int g = 0; g < 3 && !cancelled; g++) {
        updateMacString();
        showOled2Lines(groupTitles[g], ps3MacStr, 4, 22, 4, 50);

        int idleTicks = 0; // 每 50ms +1，滿 600 次 = 30 秒逾時
        bool groupDone = false;
        while (!groupDone && !cancelled) {
            if (tubit.readButton(Button_A) || tubit.readButton(Button_B)) {
                int holdTicks = 0;
                int btnRes = settleMainboardButtonPress(holdTicks);
                idleTicks = 0;
                if (btnRes == 3) {
                    groupDone = true;
                } else if (btnRes == 2) {
                    *tensPtr[g] = (*tensPtr[g] == 9) ? 0 : (*tensPtr[g] + 1);
                    updateMacString();
                    showOled2Lines(groupTitles[g], ps3MacStr, 4, 22, 4, 50);
                } else if (btnRes == 1) {
                    *onesPtr[g] = (*onesPtr[g] == 9) ? 0 : (*onesPtr[g] + 1);
                    updateMacString();
                    showOled2Lines(groupTitles[g], ps3MacStr, 4, 22, 4, 50);
                }
            } else {
                delay(50);
                idleTicks++;
                if (idleTicks >= 600) {
                    cancelled = true;
                }
            }
        }
    }

    if (cancelled) {
        mac4t = bak4t; mac4o = bak4o;
        mac5t = bak5t; mac5o = bak5o;
        mac6t = bak6t; mac6o = bak6o;
        updateMacString();
        showOled2Lines("PAIR CANCEL", "RESTORED", 16, 22, 24, 50);
        delay(1000);
        if (carType == 0) {
            refreshOled = 1;
        } else {
            showOledLabelAndInt("B:GUN ANGLE", gunAngle, 12, 22, 52, 50);
        }
        return;
    }

    updateMacString();
    saveMacToNVS();
    showOled2Lines("PS3 MAC SAVED!", ps3MacStr, 4, 22, 4, 50);
    delay(1000);
    ESP.restart();
}

// ============================================================================
// v2 修正 E6：全國賽 7 段自動化執行流程 (每段間檢查 SELECT+START 緊急中止)
// ============================================================================
bool checkAutoAbort() {
    if (Ps3.data.button.select && Ps3.data.button.start) {
        mtc.driveVectorOpen(0, 0, 0);
        abortAuto = 1;
        mode = 0; // v2.1 修正 1：中止後改設模式 0（底盤鎖住、P1~P7 保留），不是模式 2
        showOled2Lines("AUTO ABORT", "READY AGAIN", 16, 22, 16, 50);
        delay(1000);
        refreshOled = 1;
        // 中止處理最後加「重複直到 SELECT 與 START 都放開（每次等 0.05 秒）」
        while (Ps3.data.button.select || Ps3.data.button.start) {
            delay(50);
        }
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

    // 2. 前半場：P1 前進 -> P2 左移 -> P3 前進到齒輪前 6 cm (每段前檢查 SELECT+START 中止)
    //    v2.2 修正 1：MTC +X 是車子右手邊，左移要送負值
    if (!checkAutoAbort()) mtc.moveSCurve(0,   p1, 0, 1000, 800, -800, 0, 0);
    if (!checkAutoAbort()) mtc.moveSCurve(-p2, 0,  0, 800,  600, -600, 0, 0);
    if (!checkAutoAbort()) mtc.moveSCurve(0,   p3, 0, 1000, 800, -800, 0, 0);

    // 3. 夾取齒輪：v2.2 修正 3：先降手臂，再慢速前進 6 cm 套住齒輪後夾緊
    if (!checkAutoAbort()) {
        ATARM_LiftSet(10, 0.8);
        mtc.moveSCurve(0, 6, 0, 400, 400, -400, 0, 0);
        // v2.2 修正 7：夾緊花 1 秒慢慢夾、再等 1 秒確定夾穩，抬升也花 1 秒
        // （ATARM 的秒數參數是 int，0.5、0.8 會被截成 0＝瞬間轉到定位、不等待）
        ATARM_ClawCtrl(true, 1);
        delay(1000);
        ATARM_LiftSet(65, 1);
    }

    // 4. 後半場：P4 右移 -> P5 前進 -> P6 右移 -> P7 前進到佔領台前（v2.2 修正 4：夾著齒輪降速）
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
        showOled2Lines("AUTO DONE!", "PRESS SELECT", 16, 22, 8, 50);
    }
}

// ============================================================================
// Arduino Setup & Loop
// ============================================================================
void setup() {
    tubit.init();
    display.begin(0x3C, true);

    // 讀取 NVS 記憶之 MAC、車種與 P1~P7
    loadFromNVS();

    // v2 修正 D：開機只初始化記憶中的那一組機構，避免同時佔用 S0
    if (carType == 0) {
        initClawHardware();
    } else {
        initGunHardware();
    }

    // v2 修正 C：開機顯示 A+B:SET PS3 MAC 與目前 MAC，進入 3 秒配對視窗 (每 0.05 秒偵測一次)
    showOled2Lines("A+B:SET PS3 MAC", ps3MacStr, 4, 22, 4, 50);
    for (int bootTick = 0; bootTick < 60; bootTick++) {
        if (tubit.readButton(Button_A) || tubit.readButton(Button_B)) {
            int holdTicks = 0;
            int btnRes = settleMainboardButtonPress(holdTicks);
            if (btnRes == 3) {
                runPs3MacPairingWizard();
            }
        }
        delay(50);
    }

    // 配對視窗結束後才啟動 PS3 藍牙
    Ps3.begin(ps3MacStr);

    // 刷新初始畫面
    if (carType == 0) {
        refreshOled = 1;
    } else {
        showOledLabelAndInt("B:GUN ANGLE", gunAngle, 12, 22, 52, 50);
    }
}

void loop() {
    // --- 1. 主控板按鍵處理 (v2 修正 A、B、C、D) ---
    // 比賽手動中 (夾爪車模式 1、2、3) 忽略主控板按鍵
    if (carType == 1 || (carType == 0 && mode == 0)) {
        if (tubit.readButton(Button_A) || tubit.readButton(Button_B)) {
            int holdTicks = 0;
            int btnRes = settleMainboardButtonPress(holdTicks);

            // A+B 按住 >= 1.5 秒 (75 * 20ms) -> 進入配對精靈
            if (btnRes == 3 && holdTicks >= 75) {
                runPs3MacPairingWizard();
            }
            // 單按 A：夾爪車模式 0 立即有效；發射車需按住 >= 1.0 秒 (50 * 20ms) 才切回夾爪車
            else if (btnRes == 1 && ((carType == 0 && mode == 0) || (carType == 1 && holdTicks >= 50))) {
                mtc.driveVectorOpen(0, 0, 0);
                carType = 0;
                mode = 0;
                refreshOled = 1;
                saveCarTypeToNVS();
                saveParamsToNVS();
                initClawHardware();
            }
            // 單按 B：只在夾爪車模式 0 有效 -> 切換為發射車
            else if (btnRes == 2 && (carType == 0 && mode == 0)) {
                mtc.driveVectorOpen(0, 0, 0);
                carType = 1;
                gunAngle = 0;
                gunBtnLock = false;
                saveCarTypeToNVS();
                saveParamsToNVS();
                initGunHardware();
                showOledLabelAndInt("B:GUN ANGLE", gunAngle, 12, 22, 52, 50);
            }
        }
    }

    // --- 2. A車：夾爪與全國賽自動化模式 (carType == 0) ---
    if (carType == 0) {
        if (mode == 0 && refreshOled == 1) {
            showOledLabelAndInt(PARAM_LABELS[paramIdx], getParam(paramIdx), 4, 22, 48, 50);
            refreshOled = 0;
            delay(250);
        }

        // v2 修正 E5：PS3 斷線時自動停車 (if-else)
        if (Ps3.isConnected()) {
            if (mode == 3) {
                // v2.1 修正 2：模式 3 長按 START 1 秒回調參模式 0 (START 單鍵在模式 3 原本無功能)
                if (Ps3.data.button.start) {
                    mtc.driveVectorOpen(0, 0, 0);
                    int startHold = 0;
                    while (Ps3.data.button.start && startHold <= 50) {
                        delay(20);
                        startHold++;
                    }
                    if (startHold > 50) {
                        mode = 0;
                        refreshOled = 1;
                        while (Ps3.data.button.start) {
                            delay(50);
                        }
                    }
                }

                // v2.1 修正 2：模式 3 手動控制恢復一般結構（不需 if-else 包住，L1 僅負責張開夾爪，不與回模式 0 操作共用按鍵）
                if (mode == 3) {
                    mtc.driveVectorOpen(
                        Ps3.data.analog.stick.lx,
                        -1 * Ps3.data.analog.stick.ly,
                        Ps3.data.analog.stick.rx
                    );
                    if (Ps3.data.button.cross)    ATARM_LiftAdd(-0.1);
                    if (Ps3.data.button.triangle) ATARM_LiftAdd(0.1);
                    if (Ps3.data.button.l1)       ATARM_ClawCtrl(false, 0.5);
                    if (Ps3.data.button.r1)       ATARM_ClawCtrl(true, 0.5);
                    if (Ps3.data.button.circle)   ATARM_PanAdd(-0.1);
                    if (Ps3.data.button.square)   ATARM_PanAdd(0.1);
                    if (Ps3.data.button.up)       ATARM_LiftSet(65, 0.5);
                    if (Ps3.data.button.down)     ATARM_LiftSet(10, 0.5);
                    if (Ps3.data.button.right)    ATARM_PanSet(55, 0.5);
                    if (Ps3.data.button.left)     ATARM_PanSet(125, 0.5);
                    if (Ps3.data.button.r2)       ATARM_PanSet(90, 0.5);
                    if (Ps3.data.button.l2)       mtc.angleToXY(-90, 255);
                }
            } else {
                // 非手動模式 (mode == 0 待命調參 或 mode == 2 自動化完成鎖輪)
                mtc.driveVectorOpen(0, 0, 0);

                if (mode == 0) {
                    if (Ps3.data.button.right) {
                        paramIdx = (paramIdx == 7) ? 1 : (paramIdx + 1);
                        refreshOled = 1;
                    }
                    if (Ps3.data.button.left) {
                        paramIdx = (paramIdx == 1) ? 7 : (paramIdx - 1);
                        refreshOled = 1;
                    }
                    if (Ps3.data.button.up) {
                        setParam(paramIdx, getParam(paramIdx) + 1);
                        refreshOled = 1;
                    }
                    if (Ps3.data.button.down) {
                        setParam(paramIdx, getParam(paramIdx) - 1);
                        refreshOled = 1;
                    }
                    if (Ps3.data.button.triangle) {
                        setParam(paramIdx, getParam(paramIdx) + 2);
                        refreshOled = 1;
                    }
                    if (Ps3.data.button.cross) {
                        setParam(paramIdx, getParam(paramIdx) - 2);
                        refreshOled = 1;
                    }
                    // v2 修正 E3：L2 + R2 一鍵還原預設值並顯示 RESET! 0.5 秒
                    if (Ps3.data.button.l2 && Ps3.data.button.r2) {
                        for (int i = 1; i <= 7; i++) setParam(i, DEFAULT_P[i]);
                        showOled2Lines("PARAM RESET", "RESET!", 12, 22, 40, 50);
                        delay(500);
                        refreshOled = 1;
                    }
                    // v2 修正 E4 & D：模式 0 按 SELECT + R1 直接進手動，並於離開模式 0 時儲存參數
                    if (Ps3.data.button.select && Ps3.data.button.r1) {
                        saveParamsToNVS();
                        mode = 3;
                        showOled2Lines("A:CLAW MODE", "MANUAL", 12, 22, 32, 50);
                        delay(400);
                    }
                    // v2 修正 D：按 START 離開模式 0 時儲存參數並啟動自動化
                    if (Ps3.data.button.start) {
                        saveParamsToNVS();
                        runNationalCompetitionAuto();
                    }
                }

                // v2 修正 E4：模式 2 單按 SELECT 解鎖進入手動控制 (mode = 3)
                if (mode == 2 && Ps3.data.button.select) {
                    mode = 3;
                    showOled2Lines("A:CLAW MODE", "MANUAL", 12, 22, 32, 50);
                    delay(400);
                }

                // v2.1 修正 2：模式 2 長按 START 1 秒回模式 0（取代舊版 L1 加 START 組合鍵）
                if (mode == 2 && Ps3.data.button.start) {
                    mtc.driveVectorOpen(0, 0, 0);
                    int startHold = 0;
                    while (Ps3.data.button.start && startHold <= 50) {
                        delay(20);
                        startHold++;
                    }
                    if (startHold > 50) {
                        mode = 0;
                        refreshOled = 1;
                        while (Ps3.data.button.start) {
                            delay(50);
                        }
                    }
                }
            }
        } else {
            mtc.driveVectorOpen(0, 0, 0);
        }
    }
    // --- 3. B車：發射車模式 (carType == 1) ---
    else {
        // v2 修正 E5：PS3 斷線時自動停車 (if-else)
        if (Ps3.isConnected()) {
            mtc.driveVectorOpen(
                Ps3.data.analog.stick.lx,
                -1 * Ps3.data.analog.stick.ly,
                Ps3.data.analog.stick.rx / 3.0
            );

            if (Ps3.data.button.triangle && !gunBtnLock) {
                gunBtnLock = true;
                gunAngle += 1;
                PPGUN_HeadAdd(3);
                showOledLabelAndInt("B:GUN ANGLE", gunAngle, 12, 22, 52, 50);
                delay(300);
                gunBtnLock = false;
            }
            if (Ps3.data.button.cross && !gunBtnLock) {
                gunBtnLock = true;
                gunAngle -= 1;
                PPGUN_HeadAdd(-3);
                showOledLabelAndInt("B:GUN ANGLE", gunAngle, 12, 22, 52, 50);
                delay(300);
                gunBtnLock = false;
            }
            // v2.2 修正 6：L1 定速左移（180°）、R1 定速右移（0°），與按鍵左右位置一致
            if (Ps3.data.button.l1)     mtc.angleToXY(180, 100);
            if (Ps3.data.button.r1)     mtc.angleToXY(0, 100);
            if (Ps3.data.button.circle) PPGUN_PanAdd(-0.1);
            if (Ps3.data.button.square) PPGUN_PanAdd(0.1);
            if (Ps3.data.button.up) {
                PPGUN_HeadSet(45, 0.5);
                gunAngle = 15;
                showOledLabelAndInt("B:GUN ANGLE", gunAngle, 12, 22, 52, 50);
            }
            if (Ps3.data.button.down) {
                PPGUN_HeadSet(9, 0.5);
                gunAngle = 3;
                showOledLabelAndInt("B:GUN ANGLE", gunAngle, 12, 22, 52, 50);
            }
            if (Ps3.data.button.right)  PPGUN_PanSet(45, 0.5);
            if (Ps3.data.button.left)   PPGUN_PanSet(135, 0.5);
            if (Ps3.data.button.r2)     PPGUN_launch();
            if (Ps3.data.button.l2)     mtc.angleToXY(-90, 255);
        } else {
            mtc.driveVectorOpen(0, 0, 0);
        }
    }
}
