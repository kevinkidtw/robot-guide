"""產生 site/tech/code.html：.ino 程式碼導讀頁（VS Code 風格程式碼 + 右側註解）。

用法：python3 build/code_page_src.py && python3 build/build_site.py && python3 build/verify_site.py --quick

程式碼來源是 site/downloads/ 裡的 .ino（跟學生下載的是同一份），行號一一對應。
顯示時只改寫註解裡的版本修正字樣，程式本體不動；版本修正歷程不給學生看。
函式說明依據 TuBitBlock 隨附函式庫原始碼（~/.tubitblock/compiler-server/custom_libraries/）。
"""
import html
import pathlib
import re

BUILD = pathlib.Path(__file__).resolve().parent
SITE = BUILD.parent / 'site'
INO = SITE / 'downloads' / '發射與夾爪含全國賽自動化_斷電記憶版_v2.2.ino'
OUT = SITE / 'tech' / 'code.html'
TEMPLATE = BUILD / 'page-template.html'

# ---------------------------------------------------------------------------
# 1. 顯示用註解改寫（逐行替換，行數不變，行號仍與下載檔一致）
# ---------------------------------------------------------------------------
COMMENT_REWRITE = {
    9:   ('v2.2 路徑修正', ' * 程式重點：'),
    10:  ('改為', ' *   1. MTC 座標以車頭為準：+Y = 車頭前方、+X = 車子右手邊。P1~P7 是「以車子方向為準的正數距離」：'),
    15:  ('q1~q7', ' *   5. P1~P7 存在 NVS 的 q1~q7，車種與搖桿 MAC 也一起存，斷電不會消失。'),
    16:  ('L1', ' *   6. 發射車 L1 定速左移、R1 定速右移。'),
    48:  ('修正', '// P1 前進、P2 左移、P3 前進到齒輪前 6 cm、P4 右移、P5 前進、P6 右移、P7 前進到佔領台前'),
    125: ('修正', '    // 參數存在 NVS 的 q1~q7，讀不到時用 DEFAULT_P 預設值'),
    155: ('修正', '// 只在「離開模式 0」（按 START 或 SELECT+R1 進手動）以及「切換車種」時寫入'),
    197: ('修正', '// 主控板按鍵「一次按壓完整結算」共用函式'),
    206: ('修正', '    mtc.driveVectorOpen(0, 0, 0); // 主控板按鍵按下瞬間先煞停底盤，防長按結算期間失控滑行'),
    221: ('修正', '// PS3 搖桿 MAC 後三組配對精靈 (含 30 秒逾時取消 + 存檔後 ESP.restart())'),
    300: ('修正', '// 全國賽 7 段自動化執行流程 (每段間檢查 SELECT+START 緊急中止)'),
    306: ('修正', '        mode = 0; // 中止後回到模式 0（底盤鎖住、P1~P7 保留）'),
    330: ('修正', '    //    MTC +X 是車子右手邊，左移要送負值'),
    335: ('修正', '    // 3. 夾取齒輪：先降手臂，再慢速前進 6 cm 套住齒輪後夾緊'),
    339: ('修正', '        // 夾緊花 1 秒慢慢夾、再等 1 秒確定夾穩，抬升也花 1 秒'),
    346: ('修正', '    // 4. 後半場：P4 右移 -> P5 前進 -> P6 右移 -> P7 前進到佔領台前（夾著齒輪降速）'),
    375: ('修正', '    // 開機只初始化記憶中的那一組機構，避免同時佔用 S0'),
    382: ('修正', '    // 開機顯示 A+B:SET PS3 MAC 與目前 MAC，進入 3 秒配對視窗 (每 0.05 秒偵測一次)'),
    407: ('修正', '    // --- 1. 主控板按鍵處理 ---'),
    450: ('修正', '        // PS3 斷線時自動停車 (if-else)'),
    453: ('修正', '                // 模式 3 長按 START 1 秒回調參模式 0'),
    470: ('修正', '                // 模式 3 手動控制（L1 只負責張開夾爪）'),
    519: ('修正', '                    // L2 + R2 一鍵還原預設值並顯示 RESET! 0.5 秒'),
    526: ('修正', '                    // 模式 0 按 SELECT + R1 直接進手動，並於離開模式 0 時儲存參數'),
    533: ('修正', '                    // 按 START 離開模式 0 時儲存參數並啟動自動化'),
    540: ('修正', '                // 模式 2 單按 SELECT 解鎖進入手動控制 (mode = 3)'),
    547: ('修正', '                // 模式 2 長按 START 1 秒回模式 0'),
    570: ('修正', '        // PS3 斷線時自動停車 (if-else)'),
    594: ('修正', '            // L1 定速左移（180°）、R1 定速右移（0°）'),
}
LEFTOVER = re.compile(r'修正|v2\.1|v1\b|舊版|改為|不再讀取')


def load_lines():
    lines = INO.read_text(encoding='utf-8').split('\n')
    if lines and lines[-1] == '':
        lines.pop()
    for no, (must, new) in COMMENT_REWRITE.items():
        assert must in lines[no - 1], f'第 {no} 行內容變了，請更新 COMMENT_REWRITE：{lines[no - 1]}'
        lines[no - 1] = new
    left = [f'{i}: {l}' for i, l in enumerate(lines, 1) if LEFTOVER.search(l)]
    assert not left, '註解還有版本字樣：\n' + '\n'.join(left)
    return lines


# ---------------------------------------------------------------------------
# 2. 語法上色（簡易 C++ 斷詞，配色參考 VS Code Dark+）
# ---------------------------------------------------------------------------
TYPES = {'int', 'bool', 'void', 'char', 'float', 'double', 'const', 'unsigned', 'long'}
CTRL = {'if', 'else', 'for', 'while', 'switch', 'case', 'return', 'break', 'default', 'continue'}
LITS = {'true', 'false', 'nullptr'}
# Arduino／ESP32 開發環境本來就有、不必另外 #include 的
ARD = {'delay', 'snprintf', 'sizeof', 'setup', 'loop', 'ESP'}
# 函式庫提供的物件、類別、常數
LIB_OBJ = {'tubit', 'mtc', 'display', 'prefs', 'Ps3', 'Wire'}
LIB_NAMES = {'TuBitCore', 'TuMTC', 'Adafruit_SH1106G', 'Preferences', 'S0', 'S1', 'S2', 'S6', 'S7',
             'Button_A', 'Button_B', 'SH110X_WHITE'}

TOKEN = re.compile(r'''
    (?P<cmt>//.*$|/\*.*?\*/|/\*.*$)
  | (?P<pre>^\s*\#\w+)
  | (?P<inc><[\w.]+\.h>)
  | (?P<str>"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')
  | (?P<num>\b0x[0-9A-Fa-f]+\b|\b\d+(?:\.\d+)?\b)
  | (?P<id>[A-Za-z_]\w*)
  | (?P<other>.)
''', re.X)


def user_functions(lines):
    pat = re.compile(r'^(?:int|void|bool)\s+(\w+)\s*\(')
    return [m.group(1) for l in lines if (m := pat.match(l))]


def highlight(line, ufns, in_block):
    """回傳 (html, in_block)；in_block 表示仍在 /* */ 區塊註解裡。"""
    if in_block:
        end = line.find('*/')
        if end < 0:
            return f'<span class="rg-k-c">{html.escape(line)}</span>', True
        head, line = line[:end + 2], line[end + 2:]
        out = [f'<span class="rg-k-c">{html.escape(head)}</span>']
    else:
        out = []
    prev_lib = None    # 前一個識別字所屬的類別（'rg-k-l' 函式庫／'rg-k-a' 內建），後面的 .xxx 沿用同一類
    last_tok = ''
    for m in TOKEN.finditer(line):
        kind, t = m.lastgroup, m.group()
        e = html.escape(t)
        if kind == 'cmt':
            out.append(f'<span class="rg-k-c">{e}</span>')
            if t.startswith('/*') and not t.endswith('*/'):
                return ''.join(out), True
            continue
        if kind == 'pre':
            out.append(f'<span class="rg-k-p">{e}</span>')
        elif kind == 'inc':
            out.append(f'<span class="rg-k-s">{e}</span>')
        elif kind == 'str':
            out.append(f'<span class="rg-k-s">{e}</span>')
        elif kind == 'num':
            out.append(f'<span class="rg-k-n">{e}</span>')
        elif kind == 'id':
            follows_dot = last_tok == '.'
            if follows_dot and prev_lib:
                ref = 'ref-lib' if prev_lib == 'rg-k-l' else 'ref-basic'
                out.append(f'<a class="{prev_lib}" href="#{ref}">{e}</a>')
            elif t in TYPES:
                out.append(f'<span class="rg-k-t">{e}</span>')
            elif t in CTRL:
                out.append(f'<span class="rg-k-k">{e}</span>')
            elif t in LITS:
                out.append(f'<span class="rg-k-t">{e}</span>')
            elif t in ARD:
                out.append(f'<a class="rg-k-a" href="#ref-basic">{e}</a>')
                prev_lib = 'rg-k-a' if t == 'ESP' else None
                last_tok = t
                continue
            elif t in LIB_OBJ or t in LIB_NAMES or t.startswith(('ATARM_', 'PPGUN_')):
                out.append(f'<a class="rg-k-l" href="#ref-lib">{e}</a>')
                prev_lib = 'rg-k-l' if t in LIB_OBJ else None
                last_tok = t
                continue
            elif t in ufns:
                out.append(f'<a class="rg-k-f" href="#fn-{t}">{e}</a>')
            else:
                out.append(e)
            if not follows_dot:
                prev_lib = None
        else:
            out.append(e)
            if t.strip() and t != '.':
                prev_lib = None
        if t.strip():
            last_tok = t
    return ''.join(out), False


# ---------------------------------------------------------------------------
# 3. 分段與註解內容
# ---------------------------------------------------------------------------
C = '<span class="rg-code-chip is-c">C／C++ 語法</span>'
A = '<span class="rg-code-chip is-a">Arduino 內建</span>'
E = '<span class="rg-code-chip is-e">函式庫·ESP32 隨附</span>'
L = '<span class="rg-code-chip is-l">函式庫·外加</span>'

SEGMENTS = [
    dict(id='seg-header', title='檔頭說明（區塊註解）', lines=(1, 19), hl=[], note=f'''
<p>{C} 用 <code>/*</code> 開始、<code>*/</code> 結束的是<strong>區塊註解</strong>，可以寫很多行；<code>//</code> 開頭的是<strong>單行註解</strong>。註解是寫給人看的，編譯時會被忽略，不會燒進主控板。</p>
<p>這段列出用到的硬體和程式重點，接手的人先讀這裡就知道程式在做什麼。</p>'''),

    dict(id='seg-include', title='#include：載入函式庫', lines=(21, 30), hl=[], note=f'''
<p>{C} <code>#include &lt;檔名.h&gt;</code> 是「把別人寫好的程式拿進來用」。沒有載入，後面就不能呼叫那個函式庫的指令，編譯會出現「找不到」的錯誤。</p>
<div class="rg-table-wrap rg-code-mini-wrap"><table class="rg-code-mini">
<tr><td><code>Arduino.h</code></td><td>{A}</td><td>delay、snprintf 等基本指令</td></tr>
<tr><td><code>Wire.h</code></td><td>{E}</td><td>I2C 通訊，OLED 靠它傳資料</td></tr>
<tr><td><code>Preferences.h</code></td><td>{E}</td><td>斷電記憶（NVS）</td></tr>
<tr><td><code>TuBitCore.h</code></td><td>{L}</td><td>TuBit V2 主控板：按鍵、伺服馬達</td></tr>
<tr><td><code>TuMTC_V3.h</code></td><td>{L}</td><td>麥克納姆輪底盤移動</td></tr>
<tr><td><code>ATARM.h</code></td><td>{L}</td><td>機械手臂（夾爪車）</td></tr>
<tr><td><code>PPGUN.h</code></td><td>{L}</td><td>乒乓球發射器（發射車）</td></tr>
<tr><td><code>Ps3Controller.h</code></td><td>{L}</td><td>PS3 藍牙搖桿</td></tr>
<tr><td><code>Adafruit_GFX.h</code><br><code>Adafruit_SH110X.h</code></td><td>{L}</td><td>OLED 螢幕畫字</td></tr>
</table></div>
<p class="rg-code-tip">這些函式庫都已裝在鴻兔線上平台（兔比積木與線上 Arduino IDE）的編譯伺服器上，電腦不必另外安裝，詳見「燒錄＆EEPROM」頁。</p>'''),

    dict(id='seg-objects', title='建立硬體物件', lines=(32, 36), hl=[33, 34], note=f'''
<p>{C} <code>類別名稱 物件名稱;</code> 會建立一個「物件」，之後用 <code>物件名稱.指令()</code> 操作它。就像先領一台遙控車（物件），再按它的按鈕（指令）。</p>
<ul>
<li>{L} <code>tubit</code>：主控板本身。</li>
<li>{L} <code>mtc(tubit)</code>：底盤。括號裡把主控板交給它，因為輪子馬達接在主控板上。</li>
<li>{L} <code>display(128, 64, &amp;Wire)</code>：128×64 的 OLED；<code>&amp;Wire</code> 是「Wire 的位址」，讓螢幕透過 I2C 線路通訊。</li>
<li>{E} <code>prefs</code>：用來讀寫斷電記憶。</li>
</ul>'''),

    dict(id='seg-globals', title='全域變數：記住車子目前的狀態', lines=(38, 45), hl=[39, 40], note=f'''
<p>{C} 寫在所有函式<strong>外面</strong>的變數叫<strong>全域變數</strong>，每個函式都讀得到、改得到，而且值會一直保留。寫在函式<strong>裡面</strong>的是<strong>區域變數</strong>，函式結束就消失。</p>
<ul>
<li><code>int</code> 整數、<code>bool</code> 只有 <code>true</code>／<code>false</code>。</li>
<li><code>carType</code>：0 夾爪車、1 發射車。</li>
<li><code>mode</code>：整支程式的「狀態機」，0 待命調參、1 自動化中、2 自動化完成、3 手動控制。<code>loop()</code> 每一圈都先看 <code>mode</code> 再決定要做什麼。</li>
<li><code>abortAuto</code>：自動化被緊急中止時設成 1，後面的路段就不再執行。</li>
</ul>'''),

    dict(id='seg-params', title='路徑參數與陣列', lines=(47, 61), hl=[49, 50], note=f'''
<p>{C} <code>const</code> 表示「常數」，設定後不能再改，拿來放預設值最安全。</p>
<p>{C} <code>DEFAULT_P[8]</code> 是有 8 格的<strong>陣列</strong>，用 <code>DEFAULT_P[1]</code>～<code>DEFAULT_P[7]</code> 取值。陣列從第 0 格開始算，這裡故意把第 0 格空著（填 0），讓 P1 就對應第 1 格，比較不會算錯。</p>
<p>{C} <code>const char*</code> 是一段文字（字串）。<code>PARAM_LABELS</code> 是 8 個字串組成的陣列，調參時 OLED 第一行顯示的就是它。</p>'''),

    dict(id='seg-mac', title='PS3 搖桿 MAC 位址', lines=(63, 67), hl=[67], note=f'''
<p>每支 PS3 搖桿都綁著一組 MAC 位址（像車牌號碼），主控板要知道號碼才能連線。</p>
<p>{C} 程式把後三組數字拆成「十位」和「個位」各一個變數（例如 <code>mac5t = 4</code>、<code>mac5o = 5</code> 就是 45），這樣只用主控板的 A、B 兩顆鍵就能一位一位輸入。</p>
<p>{C} <code>char ps3MacStr[20]</code> 是最多放 19 個字的文字陣列（最後一格留給結尾記號），存完整的 MAC 字串。</p>'''),

    dict(id='seg-param-fn', title='getParam／setParam：用編號讀寫參數', lines=(69, 95), hl=[73, 74], fns=['getParam', 'setParam'], note=f'''
<p>{C} 這是本程式自己寫的兩個<strong>函式</strong>。函式的格式是 <code>回傳型別 名稱(參數) {{ ... }}</code>：</p>
<ul>
<li><code>int getParam(int idx)</code>：給編號 1～7，<strong>回傳</strong>對應的 P 值（<code>return</code> 就是把答案交回去）。</li>
<li><code>void setParam(int idx, int val)</code>：<code>void</code> 表示不回傳任何東西，只負責把值存進去。</li>
</ul>
<p>{C} <code>switch (idx) {{ case 1: ... }}</code> 依 <code>idx</code> 的值跳到對應的 <code>case</code>。在 <code>setParam</code> 裡每個 case 後面要加 <code>break;</code>，不然會繼續往下執行到下一個 case。</p>'''),

    dict(id='seg-oled', title='組 MAC 字串與 OLED 顯示', lines=(97, 118), hl=[98, 102, 111], fns=['updateMacString', 'showOled2Lines', 'showOledLabelAndInt'], note=f'''
<p>{A} <code>snprintf(目標, 大小, "格式", 值...)</code> 把數字填進文字樣板。<code>%d</code> 代表「這裡放一個整數」，所以 6 個 <code>%d</code> 依序填入 6 個數字。<code>sizeof(ps3MacStr)</code> 告訴它最多能寫幾個字，避免寫爆。</p>
<p>{C} <code>int x1 = 4</code> 這種寫法是<strong>預設參數</strong>：呼叫時沒給就用 4，所以 <code>showOled2Lines("A", "B")</code> 只給兩行字也能用。</p>
<p>{L} OLED 的畫法固定是：<code>clearDisplay()</code> 清空 → <code>setCursor(x, y)</code> 移到位置 → <code>print()</code> 寫字 → 最後 <code>display()</code> 才真的顯示出來。前面幾步只是畫在記憶體裡，忘了 <code>display()</code> 螢幕不會變。</p>'''),

    dict(id='seg-load', title='loadFromNVS：開機讀回斷電記憶', lines=(120, 153), hl=[121, 126, 151], fns=['loadFromNVS'], note=f'''
<p>{E} <strong>NVS</strong> 是 ESP32 裡斷電也不會消失的小記憶體，用「鍵名 → 數值」的方式存，像一本字典。</p>
<ul>
<li><code>prefs.begin("tubit_v2", true)</code>：打開名為 <code>tubit_v2</code> 的抽屜，<code>true</code> 表示只讀。</li>
<li><code>prefs.getInt("q1", DEFAULT_P[1])</code>：讀鍵名 <code>q1</code>，<strong>找不到就用後面的預設值</strong>，所以剛燒錄完第一次開機也不會出錯。</li>
<li><code>prefs.end()</code>：用完要關抽屜。</li>
</ul>
<p>{C} <code>for (int i = 1; i &lt;= 7; i++)</code> 讓 i 從 1 跑到 7，逐一檢查數值合不合理；<code>||</code> 是「或」，只要有一個條件成立就整個成立。讀到怪數字就改回預設值，這叫<strong>防呆</strong>。</p>'''),

    dict(id='seg-save', title='寫入記憶與初始化機構', lines=(155, 194), hl=[158, 186, 187], fns=['saveParamsToNVS', 'saveCarTypeToNVS', 'saveMacToNVS', 'initClawHardware', 'initGunHardware'], note=f'''
<p>{E} 寫入用 <code>prefs.begin(..., false)</code>（<code>false</code> ＝可以寫）再 <code>putInt("鍵名", 值)</code>。NVS 寫入次數有壽命限制，所以程式只在離開調參模式和換車種時才存，不會每按一次方向鍵就寫。</p>
<p>{L} <code>ATARM_INIT(S0, S7, S6)</code> 告訴手臂函式庫三顆伺服馬達接在哪：旋轉 S0、升降 S7、夾爪 S6。接著設定可動範圍：夾爪 80°（張開）～150°（夾緊）、升降 0°～65°、旋轉 55°～125°。超出範圍的指令會被自動擋下。</p>
<p>{L} <code>PPGUN_INIT(S0, S1, S2)</code>：發射器的旋轉、仰角、發射三顆馬達。兩種機構都用到 S0，所以開機只會初始化其中一種。</p>'''),

    dict(id='seg-button', title='settleMainboardButtonPress：判斷主控板按鍵', lines=(196, 218), hl=[201, 203, 209, 213], fns=['settleMainboardButtonPress'], note=f'''
<p>{L} <code>tubit.readButton(Button_A)</code>：A 鍵按著時回傳 <code>true</code>。</p>
<p>{C} <code>!</code> 是「不是」，<code>&amp;&amp;</code> 是「而且」。第 203 行意思是「A 沒按<strong>而且</strong> B 也沒按」就直接回傳 0。</p>
<p>{C} <code>while (條件) {{ ... }}</code>：條件成立就一直重複。這裡是「只要還有鍵按著就一直等」，每 20 毫秒數一次 <code>holdTicks</code>，放開後就知道按了多久（50 次 ＝ 1 秒）。</p>
<p>{C} 參數寫成 <code>int &amp;holdTicks</code>（多了 <code>&amp;</code>）叫<strong>參考</strong>：函式裡改它，呼叫的人那邊的變數也會跟著變。這樣一個函式就能同時交回「按了哪顆鍵」和「按了多久」兩個答案。</p>
<p>{A} <code>delay(20)</code>：暫停 20 毫秒。暫停期間主控板什麼都不做。</p>'''),

    dict(id='seg-pair', title='runPs3MacPairingWizard：主控板輸入搖桿 MAC', lines=(220, 297), hl=[241, 242, 259, 270, 296], fns=['runPs3MacPairingWizard'], note=f'''
<p>流程：先備份舊 MAC → 歸零 → 三組數字逐組輸入（B ＋10、A ＋1、A+B 確認）→ 存檔重開機。30 秒沒動作就還原舊值並取消。</p>
<p>{C} <code>int* tensPtr[3] = {{&amp;mac4t, ...}}</code> 是<strong>指標陣列</strong>：<code>&amp;mac4t</code> 是變數的「地址」，<code>*tensPtr[g]</code> 是「到那個地址去讀或改值」。這樣同一段程式就能依 <code>g</code> 輪流改 G4、G5、G6，不必寫三遍。</p>
<p>{C} <code>(條件) ? A : B</code> 是<strong>三元運算</strong>：條件成立取 A，否則取 B。第 259 行意思是「已經是 9 就回到 0，不然就 +1」。</p>
<p>{C} <code>for (...; g &lt; 3 &amp;&amp; !cancelled; ...)</code>：取消後就不跑下一組。<code>return;</code> 會立刻結束整個函式。</p>
<p>{A} <code>ESP.restart()</code>：讓 ESP32 重新開機，用新的 MAC 啟動藍牙。</p>'''),

    dict(id='seg-abort', title='checkAutoAbort：自動化中的緊急中止', lines=(299, 317), hl=[303, 304, 316], fns=['checkAutoAbort'], note=f'''
<p>{L} <code>Ps3.data.button.select</code>：搖桿 SELECT 鍵目前有沒有按著（<code>true</code>／<code>false</code>）。</p>
<p>{L} <code>mtc.driveVectorOpen(0, 0, 0)</code>：三個方向的速度都給 0 ＝ 立刻停車。</p>
<p>{C} 回傳型別是 <code>bool</code>：<code>true</code> 代表「已中止，不要再跑了」。第 316 行 <code>return (abortAuto != 0);</code> 讓之前已經中止過的情況也會一直回傳 <code>true</code>，後面的每一段都會被跳過。</p>
<p>注意：這個檢查只發生在<strong>兩段動作之間</strong>。底盤正在走某一段時，要等那段走完才會停。</p>'''),

    dict(id='seg-auto', title='runNationalCompetitionAuto：7 段自動化', lines=(319, 363), hl=[331, 332, 340, 341, 342, 343], fns=['runNationalCompetitionAuto'], note=f'''
<p>{C} <code>if (!checkAutoAbort()) 動作;</code>：每一段之前先問「有沒有被中止」，沒有才執行。</p>
<p>{L} <code>mtc.moveSCurve(x, y, z, 最高速, 加速度, 減速度, 起速, 末速)</code>：底盤用 S 型加減速走一段距離，走完才執行下一行。<code>x</code> 是左右（右為正）、<code>y</code> 是前後（前為正），單位 cm；<code>z</code> 是旋轉。所以左移 P2 要寫 <code>-p2</code>。</p>
<p>{L} 手臂指令：<code>ATARM_LiftSet(角度, 秒)</code> 升降、<code>ATARM_ClawCtrl(true／false, 秒)</code> 夾緊／張開、<code>ATARM_PanSet(角度, 秒)</code> 旋轉。</p>
<div class="rg-callout rg-callout-warn"><b>⚠ 秒數只能填整數：</b>手臂函式的秒數參數型別是 <code>int</code>，填 <code>0.8</code> 會被直接砍成 <code>0</code>。<code>0</code> 秒的意思是「馬上轉到目標角度、不等它轉完就往下執行」。第 341～343 行改用 <code>1</code>：夾爪花 1 秒慢慢夾、函式會等到夾完；再 <code>delay(1000)</code> 等 1 秒；抬升也花 1 秒。這樣齒輪夾穩了才離地。</div>'''),

    dict(id='seg-setup', title='setup()：開機只跑一次', lines=(365, 404), hl=[368, 369, 370, 373, 384, 396], fns=['setup'], note=f'''
<p>{A} 每支 Arduino 程式都一定有 <code>setup()</code> 和 <code>loop()</code>。<strong>通電後 <code>setup()</code> 先跑一次</strong>，接著 <code>loop()</code> 不停重複，直到斷電。</p>
<p>開機順序：</p>
<ol>
<li>{L} <code>tubit.init()</code> 初始化主控板、{L} <code>display.begin(0x3C, true)</code> 啟動 OLED（<code>0x3C</code> 是螢幕的 I2C 地址）。</li>
<li>讀回記憶，依車種只初始化一種機構。</li>
<li>{C} <code>for (bootTick = 0; bootTick &lt; 60; bootTick++)</code> 加上 <code>delay(50)</code> ＝ 60 × 0.05 秒 ＝ <strong>3 秒配對視窗</strong>，這段時間按 A+B 可以改 MAC。</li>
<li>{L} <code>Ps3.begin(ps3MacStr)</code>：視窗結束後才用記住的 MAC 啟動藍牙。</li>
</ol>'''),

    dict(id='seg-loop-btn', title='loop() 第 1 部分：主控板按鍵', lines=(406, 440), hl=[406, 409, 415, 419, 429], fns=['loop'], note=f'''
<p>{A} <code>loop()</code> 每一圈都從頭跑到尾，一秒會跑很多圈，所以按鍵是「每一圈檢查一次有沒有被按」。</p>
<p>{C} 第 409 行用括號組合條件：「發射車」<strong>或</strong>「夾爪車而且在模式 0」才處理主控板按鍵。比賽中（模式 1～3）不理會，避免撞到按鍵誤觸。</p>
<p>{C} <code>if ... else if ... else if</code>：由上往下檢查，<strong>只會執行第一個成立的</strong>。</p>
<ul>
<li>A+B 按滿 1.5 秒（75 次 × 20 ms）→ 配對精靈。</li>
<li>單按 A → 夾爪車（發射車要按滿 1 秒）。</li>
<li>單按 B → 發射車。</li>
</ul>'''),

    dict(id='seg-loop-manual', title='loop() 第 2 部分：夾爪車手動控制', lines=(442, 489), hl=[451, 472, 473, 474, 475, 476, 477, 479, 483], note=f'''
<p>{L} <code>Ps3.isConnected()</code>：搖桿有連上才控制；斷線就走最下面的 <code>else</code> 停車，防止車子失控亂跑。</p>
<p>{L} <code>Ps3.data.analog.stick.lx</code>：左搖桿左右，範圍 −128～127。<code>ly</code> 是上下，但<strong>往上推是負數</strong>，所以寫 <code>-1 * ly</code> 讓「往上推＝往前走」。</p>
<p>{L} <code>mtc.driveVectorOpen(左右, 前後, 旋轉)</code>：給速度讓車子一直走，直到下一次給新的速度。這跟 <code>moveSCurve</code>（走固定距離）不一樣。</p>
<p>{L} <code>ATARM_LiftAdd(0.1)</code>：每一圈升 0.1 度，按著不放就會慢慢升；<code>ATARM_LiftSet(65, 0.5)</code> 的 0.5 會變 0，所以按 ↑ 是直接跳到 65°。</p>
<p>{C} 第 457 行 <code>while (按著 &amp;&amp; startHold &lt;= 50)</code>：數按住多久，超過 50 次（1 秒）才回模式 0。</p>'''),

    dict(id='seg-loop-tune', title='loop() 第 3 部分：調參與模式切換', lines=(490, 567), hl=[496, 504, 520, 534, 536], note=f'''
<p>模式 0（待命調參）時，底盤鎖住不動，方向鍵改參數：</p>
<ul>
<li>{C} 第 496 行 <code>paramIdx = (paramIdx == 7) ? 1 : (paramIdx + 1);</code>：按 → 換下一個參數，到 P7 再按就回到 P1，形成循環。</li>
<li>{C} <code>setParam(paramIdx, getParam(paramIdx) + 1)</code>：先讀出現在的值、加 1、再存回去。函式可以這樣<strong>一層包一層</strong>呼叫。</li>
<li><code>refreshOled = 1</code>：只做記號「畫面要更新」，等下一圈開頭才真的重畫，避免一直重畫讓螢幕閃爍。</li>
</ul>
<p>按 START → 先 <code>saveParamsToNVS()</code> 存參數 → 呼叫 <code>runNationalCompetitionAuto()</code> 開始自動化。自動化跑完會回到這裡，<code>mode</code> 變成 2。</p>'''),

    dict(id='seg-loop-gun', title='loop() 第 4 部分：發射車', lines=(568, 617), hl=[575, 578, 579, 581, 595, 611], note=f'''
<p>{C} 第 575 行 <code>rx / 3.0</code>：把旋轉速度除以 3，讓發射車瞄準時轉得比較慢、比較好控制。寫 <code>3.0</code> 而不是 <code>3</code> 是為了用小數除法，不會被截掉小數。</p>
<p>{C} <code>gunBtnLock</code> 是一個「鎖」：按 △ 時先上鎖、調一格仰角、等 0.3 秒再解鎖，這樣按一下只會動一格，不會因為 loop 跑太快一次加很多格。</p>
<p>{L} <code>mtc.angleToXY(角度, 速度)</code>：朝某個角度定速移動。0° 往右、90° 往前、180° 往左、−90° 往後。</p>
<p>{L} <code>PPGUN_launch()</code>：先停住所有馬達，發射馬達轉到 0° 把球打出去，等 2 秒再轉回 115° 待命。這 2 秒內程式會停在這行。</p>'''),
]

# ---------------------------------------------------------------------------
# 4. 函式說明總表
# ---------------------------------------------------------------------------
USER_FNS = [
    ('getParam', 'int getParam(int idx)', '用編號 1～7 讀出 P1～P7 的值。', '調參畫面、方向鍵加減'),
    ('setParam', 'void setParam(int idx, int val)', '用編號 1～7 把新值存進 P1～P7。', '方向鍵加減、還原預設值、讀記憶防呆'),
    ('updateMacString', 'void updateMacString()', '把 6 個 MAC 數字組成 <code>20:00:00:01:45:63</code> 這樣的文字。', 'loadFromNVS、配對精靈'),
    ('showOled2Lines', 'void showOled2Lines(line1, line2, x1, y1, x2, y2)', 'OLED 清空後在兩個位置各寫一行字；位置有預設值可省略。', '幾乎所有畫面'),
    ('showOledLabelAndInt', 'void showOledLabelAndInt(line1, val, ...)', '第一行寫標題、第二行寫數字（先把數字轉成文字再交給 showOled2Lines）。', '調參畫面、發射車仰角'),
    ('loadFromNVS', 'void loadFromNVS()', '開機時從斷電記憶讀回車種、P1～P7、搖桿 MAC，數值不合理就用預設值。', 'setup'),
    ('saveParamsToNVS', 'void saveParamsToNVS()', '把 P1～P7 寫進斷電記憶。', '按 START、進手動、換車種'),
    ('saveCarTypeToNVS', 'void saveCarTypeToNVS()', '把目前車種寫進斷電記憶。', '換車種'),
    ('saveMacToNVS', 'void saveMacToNVS()', '把搖桿 MAC 寫進斷電記憶。', '配對精靈完成時'),
    ('initClawHardware', 'void initClawHardware()', '設定手臂三顆伺服馬達的接腳與可動角度範圍。', 'setup、切到夾爪車'),
    ('initGunHardware', 'void initGunHardware()', '設定發射器三顆伺服馬達的接腳。', 'setup、切到發射車'),
    ('settleMainboardButtonPress', 'int settleMainboardButtonPress(int &amp;holdTicks)', '等主控板按鍵放開後，回傳按了哪顆鍵（0 無、1 A、2 B、3 A+B），並用 holdTicks 交回按了多久。', 'setup 配對視窗、配對精靈、loop'),
    ('runPs3MacPairingWizard', 'void runPs3MacPairingWizard()', '用主控板 A、B 鍵輸入搖桿 MAC 後三組；30 秒沒動作就取消還原，完成就存檔重開機。', 'setup 配對視窗、loop 長按 A+B'),
    ('checkAutoAbort', 'bool checkAutoAbort()', '檢查有沒有按 SELECT+START；有就停車、回模式 0，並回傳 true。', '自動化每一段之前'),
    ('runNationalCompetitionAuto', 'void runNationalCompetitionAuto()', '自動化主流程：P1～P3 → 夾齒輪 → P4～P7 → 放齒輪後退。', 'loop 模式 0 按 START'),
    ('setup', 'void setup()', 'Arduino 規定的開機函式，通電後只跑一次。', '系統自動呼叫'),
    ('loop', 'void loop()', 'Arduino 規定的主迴圈，setup 結束後不停重複。', '系統自動呼叫'),
]

LIB_FNS = [
    # (函式庫, 分類, 指令, 說明)
    ('TuBitCore', 'l', 'tubit.init()', '初始化 TuBit V2 主控板（馬達、伺服、按鍵）。'),
    ('TuBitCore', 'l', 'tubit.readButton(Button_A)', '主控板 A／B 鍵按著時回傳 true。'),
    ('TuMTC', 'l', 'TuMTC mtc(tubit)', '建立底盤物件，交給它主控板。'),
    ('TuMTC', 'l', 'mtc.moveSCurve(x, y, z, vm, a, ad, Vs, Ve)', '用 S 型加減速走一段固定距離，走完才往下執行。x 右正、y 前正（cm），z 旋轉；vm 最高速度、a 加速度、ad 減速度（負數）、Vs／Ve 起始與結束速度。'),
    ('TuMTC', 'l', 'mtc.driveVectorOpen(x, y, z)', '給左右、前後、旋轉三個速度，車子會一直這樣走，直到下一次指令；全給 0 就是停車。'),
    ('TuMTC', 'l', 'mtc.angleToXY(角度, 速度)', '朝指定角度定速移動：0° 右、90° 前、180° 左、−90° 後。'),
    ('ATARM', 'l', 'ATARM_INIT(旋轉, 升降, 夾爪)', '指定手臂三顆伺服馬達的接腳，並轉到初始角度。'),
    ('ATARM', 'l', 'ATARM_SetClawRange(張開, 夾緊)', '設定夾爪張開與夾緊的角度。'),
    ('ATARM', 'l', 'ATARM_SetLiftRange(最低, 最高)／ATARM_SetPanRange(...)', '設定升降、旋轉的可動範圍，超出範圍的指令會被限制在範圍內。'),
    ('ATARM', 'l', 'ATARM_ClawCtrl(true／false, 秒)', 'true 夾緊、false 張開。秒數 ≥ 1 時分 100 小步慢慢轉、轉完才往下執行；秒數是整數，0.5、0.8 都會變 0（直接轉到定位、不等待）。'),
    ('ATARM', 'l', 'ATARM_LiftSet(角度, 秒)／ATARM_PanSet(角度, 秒)', '升降／旋轉轉到指定角度；秒數規則同上。'),
    ('ATARM', 'l', 'ATARM_LiftAdd(度)／ATARM_PanAdd(度)', '在目前角度上加減一點（不會超過範圍），按住按鍵就能慢慢調整。'),
    ('PPGUN', 'l', 'PPGUN_INIT(旋轉, 仰角, 發射)', '指定發射器三顆伺服馬達的接腳。'),
    ('PPGUN', 'l', 'PPGUN_launch()', '停住所有馬達 → 發射馬達轉到 0° 打出球 → 等 2 秒 → 轉回 115°。'),
    ('PPGUN', 'l', 'PPGUN_HeadAdd(度)／PPGUN_HeadSet(角度, 秒)', '調整仰角（0°～55°）；HeadSet 的秒數規則同手臂。'),
    ('PPGUN', 'l', 'PPGUN_PanAdd(度)／PPGUN_PanSet(角度, 秒)', '調整發射台左右旋轉（0°～180°）。'),
    ('Ps3Controller', 'l', 'Ps3.begin(mac)', '用指定的 MAC 啟動藍牙，等搖桿連線。'),
    ('Ps3Controller', 'l', 'Ps3.isConnected()', '搖桿有連上時回傳 true。'),
    ('Ps3Controller', 'l', 'Ps3.data.button.cross 等', '各按鍵目前是否按著（true／false）：cross ✕、circle ○、square □、triangle △、up／down／left／right 方向鍵、l1、r1、l2、r2、select、start。'),
    ('Ps3Controller', 'l', 'Ps3.data.analog.stick.lx／ly／rx', '搖桿類比值，−128～127；ly 往上推是負數。'),
    ('Adafruit_SH110X', 'l', 'Adafruit_SH1106G display(128, 64, &amp;Wire)', '建立 128×64 OLED 螢幕物件。'),
    ('Adafruit_SH110X', 'l', 'display.begin(0x3C, true)', '啟動螢幕；0x3C 是螢幕的 I2C 地址。'),
    ('Adafruit_GFX', 'l', 'display.clearDisplay()／setFont()／setTextSize()／setTextColor()', '清空畫面、使用預設字型、字的大小、字的顏色。'),
    ('Adafruit_GFX', 'l', 'display.setCursor(x, y)／display.print(文字)', '移動到座標 (x, y)，在那裡寫字。'),
    ('Adafruit_SH110X', 'l', 'display.display()', '把畫好的內容真正送到螢幕上。'),
    ('Wire', 'e', 'Wire', 'I2C 通訊物件，OLED 透過它和主控板溝通。'),
    ('Preferences', 'e', 'prefs.begin(名稱, 只讀?)／prefs.end()', '打開／關閉一個 NVS 儲存區；第二個參數 true 只讀、false 可寫。'),
    ('Preferences', 'e', 'prefs.getInt(鍵名, 預設值)', '讀整數，找不到鍵名就回傳預設值。'),
    ('Preferences', 'e', 'prefs.putInt(鍵名, 值)', '寫入整數，斷電也會保留。'),
]

BASIC = [
    ('a', 'setup()／loop()', 'Arduino 規定的兩個函式：setup 開機跑一次，loop 之後不停重複。'),
    ('a', 'delay(毫秒)', '暫停指定的毫秒數（1000 毫秒 = 1 秒）。暫停時主控板不做別的事，按鍵也不會被讀到。'),
    ('a', 'snprintf(目標, 大小, "格式", 值...)', '把數字填進文字樣板，%d 代表一個整數。來自 C 語言標準函式庫，Arduino.h 已經帶進來。'),
    ('a', 'sizeof(變數)', '取得變數占幾個位元組，常用來告訴函式「最多寫多少」。'),
    ('a', 'ESP.restart()', '讓 ESP32 重新開機。ESP32 開發環境內建，不必另外 #include。'),
    ('c', 'int／bool／char／float／double', '變數型別：整數、真假、字元、小數。int 存不了小數，小數放進 int 會被直接砍掉。'),
    ('c', 'const', '常數，設定後不能再改。'),
    ('c', '陣列 名稱[數量]', '一排同型別的格子，從第 0 格開始編號。'),
    ('c', 'if／else if／else', '條件判斷，由上往下只執行第一個成立的。'),
    ('c', 'switch／case／break', '依數值跳到對應的 case；記得 break，不然會一路往下執行。'),
    ('c', 'for (起點; 條件; 每次做)', '固定次數的重複，例如 i 從 1 跑到 7。'),
    ('c', 'while (條件)', '條件成立就一直重複，常用來「等到放開按鍵」。'),
    ('c', 'return', '結束函式，並把值交回給呼叫的人。'),
    ('c', '&amp;&amp;／||／!', '而且／或／不是。'),
    ('c', '條件 ? A : B', '三元運算：成立取 A，不成立取 B。'),
    ('c', '&amp;變數／*指標', '取地址／到那個地址存取值；參數寫 int &amp;x 叫參考，函式內改了外面也會變。'),
    ('c', '// 與 /* */', '註解，給人看的，不會被執行。'),
    ('c', '#include &lt;檔名.h&gt;', '載入函式庫，之後才能用它的指令。'),
]


# ---------------------------------------------------------------------------
# 5. 組頁面
# ---------------------------------------------------------------------------
def render_editor(lines, start, end, hl, ufns):
    in_block = False
    # 若起始行落在區塊註解內，先掃描前面的行決定狀態
    for l in lines[:start - 1]:
        _, in_block = highlight(l, ufns, in_block)
    rows = []
    for no in range(start, end + 1):
        code, in_block = highlight(lines[no - 1], ufns, in_block)
        cls = 'rg-code-line is-hl' if no in hl else 'rg-code-line'
        rows.append(f'<div class="{cls}"><span class="rg-code-ln">{no}</span><span class="rg-code-lc">{code or " "}</span></div>')
    return ('<div class="rg-code-editor" role="region" aria-label="第 %d 到 %d 行程式碼" tabindex="0">'
            '<div class="rg-code-lines">%s</div></div>') % (start, end, ''.join(rows))


def build_body(lines):
    ufns = set(user_functions(lines))
    fname = INO.name
    outline = ''.join(
        f'<li><a href="#{s["id"]}"><span class="rg-code-outline-ln">{s["lines"][0]}–{s["lines"][1]}</span>{s["title"]}</a></li>'
        for s in SEGMENTS)
    segs = []
    for s in SEGMENTS:
        a, b = s['lines']
        anchors = ''.join(f'<span id="fn-{f}" class="rg-code-anchor"></span>' for f in s.get('fns', []))
        segs.append(f'''
  <section class="rg-code-seg" id="{s['id']}">
    {anchors}
    <div class="rg-code-pane">
      <div class="rg-code-tab"><span class="rg-code-dot"></span><span class="rg-code-fname">{html.escape(fname)}</span><span class="rg-code-range">第 {a}–{b} 行</span></div>
      {render_editor(lines, a, b, s['hl'], ufns)}
    </div>
    <aside class="rg-code-note">
      <h3>{s['title']}</h3>
      {s['note'].strip()}
    </aside>
  </section>''')

    chip = {'l': L, 'e': E, 'a': A, 'c': C}
    seg_of = {f: s['id'] for s in SEGMENTS for f in s.get('fns', [])}
    user_rows = ''.join(
        f'<tr><td><a href="#{seg_of[n]}"><code>{sig}</code></a></td><td>{desc}</td><td>{where}</td></tr>'
        for n, sig, desc, where in USER_FNS)
    lib_rows = ''.join(
        f'<tr><td><code>{lib}</code><br>{chip[k]}</td><td><code>{sig}</code></td><td>{desc}</td></tr>'
        for lib, k, sig, desc in LIB_FNS)
    basic_rows = ''.join(
        f'<tr><td>{chip[k]}</td><td><code>{sig}</code></td><td>{desc}</td></tr>' for k, sig, desc in BASIC)

    missing = ufns - {n for n, *_ in USER_FNS}
    assert not missing, f'函式總表缺少：{missing}'
    missing = ufns - set(seg_of)
    assert not missing, f'分段沒有標記函式定義：{missing}'

    return f'''
  <section class="rg-section" id="how-to-read">
    <h2>一、怎麼讀這一頁</h2>
    <p>下面把 <code>.ino</code> 程式從頭到尾切成 19 段，左邊是程式碼（行號和下載的檔案一樣），右邊是這段在做什麼、用到哪些語法。<strong>點程式碼裡有底線的字</strong>，可以跳到它的說明；自己寫的函式會跳到定義它的那一段。</p>
    <p>程式裡的指令分成三種，看顏色就分得出來：</p>
    <div class="rg-table-wrap">
      <table class="rg-table rg-code-legend">
        <thead><tr><th>種類</th><th>在程式碼裡的樣子</th><th>要不要另外載入</th><th>例子</th></tr></thead>
        <tbody>
          <tr><td>{C}</td><td><span class="rg-code-sample"><span class="rg-k-t">int</span> <span class="rg-k-k">if</span> <span class="rg-k-k">for</span></span></td><td>不用，C／C++ 語言本身就有</td><td><code>int</code>、<code>if</code>、<code>for</code>、<code>while</code>、<code>switch</code>、陣列、指標</td></tr>
          <tr><td>{A}</td><td><span class="rg-code-sample"><span class="rg-k-a">delay</span> <span class="rg-k-a">setup</span></span></td><td>不用，Arduino／ESP32 開發環境本來就有</td><td><code>setup()</code>、<code>loop()</code>、<code>delay()</code>、<code>snprintf()</code>、<code>ESP.restart()</code></td></tr>
          <tr><td>{E}</td><td rowspan="2"><span class="rg-code-sample"><span class="rg-k-l">mtc</span>.<span class="rg-k-l">moveSCurve</span></span></td><td>要寫 <code>#include</code>；ESP32 開發環境本身就附了</td><td><code>Wire</code>、<code>Preferences</code>（斷電記憶）</td></tr>
          <tr><td>{L}</td><td>要寫 <code>#include</code>；不是 ESP32 本身附的，是另外加進來的。鴻兔線上平台已經裝好</td><td><code>tubit</code>、<code>mtc</code>、<code>ATARM_…</code>、<code>PPGUN_…</code>、<code>Ps3</code>、<code>display</code></td></tr>
        </tbody>
      </table>
    </div>
    <p>自己在這支程式裡寫的函式（例如 <span class="rg-code-sample"><span class="rg-k-f">getParam</span></span>）用黃色表示。</p>
  </section>

  <section class="rg-section" id="structure">
    <h2>二、整支程式的骨架</h2>
    <p>Arduino 程式由上到下大致分成四塊。主控板通電後，會先跑一次 <code>setup()</code>，接著不停重複 <code>loop()</code>；其他函式都要被 <code>setup()</code> 或 <code>loop()</code> 呼叫才會執行。</p>
    <ol class="rg-code-flow">
      <li><b>載入函式庫</b><span>#include，第 21–30 行</span></li>
      <li><b>建立物件、宣告變數</b><span>第 32–67 行</span></li>
      <li><b>自己寫的函式</b><span>讀寫參數、OLED、記憶、配對、自動化，第 69–363 行</span></li>
      <li><b>setup()</b><span>開機跑一次，第 368–404 行</span></li>
      <li><b>loop()</b><span>一直重複，第 406–617 行</span></li>
    </ol>
    <nav class="rg-code-outline" aria-label="程式大綱">
      <div class="rg-code-outline-title">大綱（點了直接跳到那一段）</div>
      <ol>{outline}</ol>
    </nav>
  </section>

  <section class="rg-section rg-code-walk" id="walkthrough">
    <h2>三、逐段導讀</h2>
    {''.join(segs)}
  </section>

  <section class="rg-section" id="ref-user">
    <h2>四、自己寫的函式（共 {len(USER_FNS)} 個）</h2>
    <p>這些函式在函式庫裡找不到，是這支程式自己定義的。點函式名稱可以回到程式碼。</p>
    <div class="rg-table-wrap"><table class="rg-table rg-code-ref">
      <thead><tr><th>函式</th><th>做什麼</th><th>在哪裡被用到</th></tr></thead>
      <tbody>{user_rows}</tbody>
    </table></div>
  </section>

  <section class="rg-section" id="ref-lib">
    <h2>五、函式庫指令（需要 #include）</h2>
    <p>以下指令都要先在檔案開頭 <code>#include</code> 對應的函式庫才能用。這些函式庫都已裝在鴻兔線上平台的編譯伺服器上，用兔比積木或鴻兔線上 Arduino IDE 編譯時不必另外安裝。</p>
    <div class="rg-table-wrap"><table class="rg-table rg-code-ref">
      <thead><tr><th>函式庫</th><th>指令</th><th>說明</th></tr></thead>
      <tbody>{lib_rows}</tbody>
    </table></div>
  </section>

  <section class="rg-section" id="ref-basic">
    <h2>六、基礎指令與語法（不必另外載入）</h2>
    <div class="rg-table-wrap"><table class="rg-table rg-code-ref">
      <thead><tr><th>種類</th><th>指令／語法</th><th>說明</th></tr></thead>
      <tbody>{basic_rows}</tbody>
    </table></div>
  </section>
'''


STYLE = '''
  <style>
    /* .ino 程式碼導讀頁：編輯器固定用 VS Code 深色配色（兩種主題都一樣） */
    .rg-code-editor, .rg-code-sample {
      --ed-bg: #1e1e1e; --ed-fg: #d4d4d4; --ed-ln: #a0a0a0; --ed-hl: #26313f;
      --ed-c: #7fb86a; --ed-k: #d08ccb; --ed-t: #5aa7e6; --ed-s: #d69a7e; --ed-n: #b5cea8;
      --ed-f: #dcdcaa; --ed-a: #4fc1ff; --ed-l: #ffb86b; --ed-p: #d08ccb;
    }
    .rg-code-chip { display: inline-block; font-size: 0.75em; font-weight: 700; line-height: 1.3;
      padding: 0.05em 0.5em; border-radius: 999px; border: 1px solid; white-space: nowrap; vertical-align: 0.1em; }
    .rg-code-chip.is-c { color: var(--ok); border-color: var(--ok); background: var(--ok-soft); }
    .rg-code-chip.is-a { color: var(--accent); border-color: var(--accent); background: var(--accent-soft); }
    .rg-code-chip.is-e { color: var(--ink-2); border-color: var(--rule); background: var(--sunk); }
    .rg-code-chip.is-l { color: var(--warn); border-color: var(--warn); background: var(--warn-soft); }
    .rg-code-sample { display: inline-block; background: var(--ed-bg); color: var(--ed-fg); padding: 0.1em 0.5em;
      border-radius: 4px; font-family: ui-monospace, "SFMono-Regular", Menlo, Monaco, Consolas, monospace; font-size: 0.9em; }
    .rg-code-legend td { vertical-align: middle; }

    .rg-code-flow { list-style: none; counter-reset: f; padding: 0; margin: 0.75rem 0 1rem;
      display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 0.5rem; }
    .rg-code-flow li { counter-increment: f; background: var(--sunk); border: 1px solid var(--hair);
      border-radius: 8px; padding: 0.6rem 0.7rem; position: relative; }
    .rg-code-flow li::before { content: counter(f); display: inline-grid; place-items: center; width: 1.4em; height: 1.4em;
      border-radius: 50%; background: var(--accent); color: var(--card); font-size: 0.8em; font-weight: 700; margin-right: 0.35em; }
    .rg-code-flow b { font-size: 0.95em; }
    .rg-code-flow span { display: block; color: var(--ink-3); font-size: 0.82em; margin-top: 0.2rem; }

    .rg-code-outline { border: 1px solid var(--hair); border-radius: 8px; background: var(--card); padding: 0.75rem 1rem; }
    .rg-code-outline-title { font-weight: 700; font-size: 0.9em; color: var(--ink-2); margin-bottom: 0.4rem; }
    .rg-code-outline ol { margin: 0; padding: 0; list-style: none; columns: 2; column-gap: 1.5rem; }
    .rg-code-outline li { break-inside: avoid; margin: 0.1rem 0; }
    .rg-code-outline a { display: flex; gap: 0.6rem; padding: 0.2rem 0; text-decoration: none; }
    .rg-code-outline a:hover { text-decoration: underline; }
    .rg-code-outline-ln { font-family: ui-monospace, Menlo, monospace; font-size: 0.8em; color: var(--ink-3);
      min-width: 5.2em; padding-top: 0.15em; }

    .rg-code-seg { display: grid; grid-template-columns: minmax(0, 1.55fr) minmax(0, 1fr); gap: 1rem;
      align-items: start; margin: 1.25rem 0 1.75rem; scroll-margin-top: 6rem; position: relative; }
    .rg-code-anchor { position: absolute; top: -6rem; }
    .rg-code-pane { border-radius: 8px; overflow: hidden; border: 1px solid #333; box-shadow: var(--shadow); min-width: 0; }
    .rg-code-tab { display: flex; align-items: center; gap: 0.5rem; background: #252526; color: #cccccc;
      font-size: 0.78rem; padding: 0.45rem 0.75rem; border-bottom: 1px solid #333; white-space: nowrap; overflow: hidden; }
    .rg-code-dot { width: 0.6rem; height: 0.6rem; border-radius: 50%; background: #4fc1ff; flex: none; }
    .rg-code-fname { min-width: 0; overflow: hidden; text-overflow: ellipsis; }
    .rg-code-range { margin-left: auto; color: #9d9d9d; flex: none; padding-left: 0.5rem; }
    .rg-code-editor { background: var(--ed-bg); color: var(--ed-fg); overflow-x: auto; padding: 0.5rem 0;
      font-family: ui-monospace, "SFMono-Regular", Menlo, Monaco, Consolas, monospace; font-size: 0.8rem; line-height: 1.55; }
    .rg-code-editor:focus-visible { outline: 2px solid var(--ed-a); outline-offset: -2px; }
    .rg-code-lines { min-width: max-content; }
    .rg-code-line { display: flex; padding-right: 1rem; border-left: 3px solid transparent; }
    .rg-code-line.is-hl { background: var(--ed-hl); border-left-color: var(--ed-a); }
    .rg-code-ln { flex: none; width: 3.2em; text-align: right; padding-right: 1em; color: var(--ed-ln); user-select: none; }
    .rg-code-lc { white-space: pre; }
    .rg-k-c { color: var(--ed-c); font-style: italic; }
    .rg-k-k { color: var(--ed-k); }
    .rg-k-t { color: var(--ed-t); }
    .rg-k-s { color: var(--ed-s); }
    .rg-k-n { color: var(--ed-n); }
    .rg-k-p { color: var(--ed-p); }
    .rg-code-editor a, .rg-code-sample a { text-decoration: none; }
    .rg-k-f { color: var(--ed-f); }
    .rg-k-a { color: var(--ed-a); }
    .rg-k-l { color: var(--ed-l); }
    a.rg-k-f, a.rg-k-a, a.rg-k-l { border-bottom: 1px dotted currentColor; }
    a.rg-k-f:hover, a.rg-k-a:hover, a.rg-k-l:hover { border-bottom-style: solid; }

    .rg-code-note { background: var(--card); border: 1px solid var(--hair); border-left: 4px solid var(--accent);
      border-radius: 8px; padding: 0.85rem 1rem; position: sticky; top: 6rem; min-width: 0; }
    .rg-code-note h3 { margin: 0 0 0.5rem; font-size: 1.02rem; }
    .rg-code-note p, .rg-code-note li { font-size: 0.92rem; }
    .rg-code-note p { margin: 0 0 0.55rem; }
    .rg-code-note ul, .rg-code-note ol { margin: 0 0 0.55rem; padding-left: 1.2rem; }
    .rg-code-note .rg-callout { font-size: 0.9rem; margin: 0.5rem 0 0; }
    .rg-code-tip { color: var(--ink-3); font-size: 0.85rem !important; }
    .rg-code-mini { width: 100%; border-collapse: collapse; font-size: 0.85rem; margin: 0.3rem 0 0.6rem; }
    .rg-code-mini tr { display: grid; grid-template-columns: max-content minmax(0, 1fr); column-gap: 0.5rem;
      border-top: 1px solid var(--hair); padding: 0.35rem 0; }
    .rg-code-mini td { padding: 0; }
    .rg-code-mini td:nth-child(3) { grid-column: 1 / -1; color: var(--ink-2); margin-top: 0.15rem; }
    .rg-code-mini-wrap { margin: 0.3rem 0 0.6rem; border: 0; }

    @media (max-width: 960px) {
      .rg-code-seg { grid-template-columns: minmax(0, 1fr); gap: 0.6rem; }
      .rg-code-note { position: static; }
      .rg-code-flow { grid-template-columns: minmax(0, 1fr); }
      .rg-code-outline ol { columns: 1; }
    }
    @media (max-width: 640px) {
      .rg-code-ref thead { display: none; }
      .rg-code-ref, .rg-code-ref tbody, .rg-code-ref tr, .rg-code-ref td { display: block; width: 100%; }
      .rg-code-ref tr { border-top: 1px solid var(--rule); padding: 0.55rem 0.75rem; }
      .rg-code-ref td { border: 0 !important; padding: 0.1rem 0 !important; }
      .rg-code-ref td:first-child { font-weight: 700; }
      .rg-code-ref code { word-break: normal; overflow-wrap: anywhere; }
    }
    @media print {
      .rg-code-seg { grid-template-columns: minmax(0, 1fr); break-inside: avoid; }
      .rg-code-note { position: static; }
      .rg-code-editor { overflow: visible; font-size: 0.7rem; }
    }
  </style>
'''


def lum(h):
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def check_editor_contrast():
    bg = lum('#1e1e1e'), lum('#26313f')
    for name, col in re.findall(r'--ed-(\w+): (#[0-9a-f]{6})', STYLE):
        if name in ('bg', 'hl'):
            continue
        for b in bg:
            ratio = (max(lum(col), b) + 0.05) / (min(lum(col), b) + 0.05)
            assert ratio >= 4.5, f'編輯器配色 --ed-{name} 對比 {ratio:.2f} 不足 4.5'


def main():
    check_editor_contrast()
    lines = load_lines()
    body = build_body(lines)
    page = TEMPLATE.read_text(encoding='utf-8')
    page = (page.replace('__TITLE__', '程式碼導讀')
                .replace('__KICKER__', 'CODE WALKTHROUGH · .INO 程式語法與函式說明')
                .replace('__H1__', '.ino 程式碼導讀：一行一行看懂機器人程式')
                .replace('__DEK__', '用編輯器的樣子逐段呈現程式碼，旁邊說明每一段在做什麼、每個函式的用途，並標出哪些是基礎語法、哪些需要載入函式庫。')
                .replace('__BODY__', body)
                .replace('__ROOT__', '../')
                .replace('</head>', STYLE + '</head>', 1))
    OUT.write_text(page, encoding='utf-8')
    print(f'已產生 {OUT.relative_to(SITE.parent)}（{len(lines)} 行程式、{len(SEGMENTS)} 段）')


if __name__ == '__main__':
    main()
