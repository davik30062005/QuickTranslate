# QuickTranslate

Gõ tiếng Việt có dấu hoặc không dấu (kèm teencode, viết tắt, lỗi Telex) → AI khôi phục dấu theo ngữ cảnh cả câu rồi dịch sang Anh / Trung / Indo / Hàn → kết quả vào Clipboard → `Ctrl + V` vào chat.

## Tải về

Tải bản `.exe` dựng sẵn ở mục [Releases](https://github.com/davik30062005/ValoQuickTranslate/releases/latest) (không kèm API key), giải nén ra một thư mục cố định, mở `config.json` điền key rồi chạy `QuickTranslate.exe`. Xem `HUONG_DAN.txt` trong file zip.

## Cài đặt nhanh (chạy từ mã nguồn)

```powershell
pip install -r requirements.txt
```

1. Chép `config.example.json` thành `config.json` (hoặc chạy app một lần, app tự tạo `config.json`), rồi điền `api_key`. `config.json` đã nằm trong `.gitignore` nên key không bị đưa lên Git. Mặc định dùng **Claude Haiku** (`"provider": "anthropic"`, `"model": "claude-haiku-5-5"`): tạo key ở console.anthropic.com.
   Muốn dùng OpenAI hoặc dịch vụ tương thích OpenAI: đặt `"provider": "openai"`, sửa `model` (vd `gpt-4o-mini`) và `base_url` nếu cần.
   Muốn dùng **Gemini**: `"provider": "gemini"`, `"model": "gemini-flash-latest"`, `api_key` lấy ở aistudio.google.com (không cần `base_url`).
2. Chạy nền không hiện CMD:

```powershell
pythonw main.py
```

Hoặc đóng gói thành `.exe`: chạy `build_exe.bat` → `dist\QuickTranslate.exe` (để `config.json` cạnh file exe).

## Cách dùng

1. Đặt Valorant ở chế độ **Windowed Fullscreen** (Fullscreen độc quyền sẽ che ô nhập).
2. Bấm **2 lần nhanh phím Right Alt** → ô nhập hiện ở góc dưới bên trái.
3. Gõ, ví dụ `toi nay ban co ban ko` → `Enter`. Bấm **2 lần Right Alt** lần nữa để hủy (Esc không đóng ô nhập).
4. Viền chuyển xanh + beep = đã copy. Mở chat trong game, `Ctrl + V`, `Enter`.

**Kiểm tra & dạy app hiểu đúng:** sau mỗi lần dịch, một ô nhỏ (không chiếm focus) hiện *Hiểu là: <câu tiếng Việt có dấu>* trong 4 giây. Nếu AI hiểu sai: bấm 2 lần Right Alt → **Tab** → ô nhập điền sẵn câu AI đã hiểu → sửa lại cho đúng → `Enter`. App dịch lại và **ghi nhớ** cách hiểu này vào `learned.json`; lần sau gặp câu có chữ giống, AI dùng lại cách hiểu đó.

**Từ điển riêng:** menu khay → *Từ điển riêng* (`user_dict.json`). Thêm dòng `"chữ bạn gõ": "nghĩa"`, ví dụ `"nc": "nước"`, `"Tũn": "tên bạn tôi, giữ nguyên"`. Lưu file là dùng ngay; chỉ những mục có trong câu mới được gửi kèm.

**Gõ sót Telex/VNI** (bộ gõ đang tắt): app tự đổi trước khi gửi, ví dụ `dduowcj` → `được`, `tie61ng` → `tiếng`. Chữ chỉ có 1 dấu hiệu Telex (vd `quas`) chỉ được đổi khi trong câu đã có chữ Telex chắc chắn, để không làm hỏng chữ tiếng Anh.

**Ngôn ngữ dịch:** menu khay → *Ngôn ngữ dịch* → Anh / Trung / Indonesia / Hàn.

**Dịch ngược (Anh/Trung/Indo/Hàn → Việt):** `Ctrl + C` tin nhắn → bấm nhanh 2 lần **Right Ctrl** → ô viền xanh hiện nghĩa tiếng Việt. `Esc`/`Enter`/click ra ngoài để đóng.

**Dịch giọng nói (Việt → ngôn ngữ đang chọn):** **giữ Right Shift** và nói tiếng Việt → nhả phím → Groq Whisper chép lời, Claude dịch, kết quả vào Clipboard (beep) → `Ctrl + V`. Ô kết quả hiện lên nhưng **không chiếm focus** của game. Cần key miễn phí ở console.groq.com → dán vào `voice_api_key`. Bật/tắt ở menu khay *Dịch giọng nói*.

Menu ở icon khay hệ thống: *Đổi phím tắt* (bấm phím mới), *Mở file cấu hình*, *Khởi động cùng Windows* (bật/tắt, mặc định bật qua `"autostart": true`), *Thoát*.

## config.json

| Khóa | Ý nghĩa |
|---|---|
| `provider` | `anthropic` (Claude, mặc định), `openai` (OpenAI / API tương thích OpenAI) hoặc `gemini`. |
| `reasoning_effort` | Chỉ cho `openai`/`gemini`. Trống = Gemini dùng `low` (nhanh). Đặt `medium` nếu muốn đoán kỹ hơn (chậm hơn). |
| `api_key`, `model`, `base_url` | `api_key` trống thì đọc `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` / `GEMINI_API_KEY`. `base_url` trống = endpoint mặc định của provider. |
| `timeout` | Giây chờ API (mặc định 3.0; khi bật suy nghĩ tự cộng thêm 6 giây). |
| `think_effort` | Claude suy nghĩ trước khi dịch: `medium` (mặc định, ~1,7 giây, chính xác hơn), `low`, `high`, hoặc `off` (nhanh nhất ~1 giây). Gõ thêm `,` `.` giữa các cụm giúp đoán đúng hơn. |
| `trigger_key` | Tên phím pynput: `alt_gr`, `alt_r`, `ctrl_r`, `f8`, `caps_lock`, hoặc 1 ký tự. |
| `reverse_key` | Phím dịch ngược sang tiếng Việt (mặc định `ctrl_r`). |
| `target_lang` | Ngôn ngữ đích khi dịch từ tiếng Việt: `en` (Anh, mặc định), `zh` (Trung giản thể), `id` (Indonesia), `ko` (Hàn). Đổi nhanh ở menu khay *Ngôn ngữ dịch*. |
| `double_tap_ms` | Khoảng cách tối đa giữa 2 lần bấm (350). |
| `box_x`, `box_y` | Vị trí ô nhập (px). Số âm = tính từ mép phải / mép dưới. |
| `voice_enabled`, `voice_key` | Bật dịch giọng nói; phím giữ để nói (mặc định `shift_r`). |
| `voice_api_key` | Key Groq (trống thì đọc `GROQ_API_KEY`). `voice_base_url`, `voice_model` (`whisper-large-v3-turbo`, chính xác hơn: `whisper-large-v3`), `voice_lang` (`vi`). |
| `gemini_api_key`, `voice_fallback_model` | Dự phòng giọng nói: Groq lỗi / hết lượt thì tự dùng Gemini (`gemini-flash-lite-latest`). Key lấy ở aistudio.google.com; trống thì đọc `GEMINI_API_KEY`. |
| `voice_max_s`, `voice_show_s` | Ghi âm tối đa (30 giây); thời gian hiện kết quả (6 giây). |
| `show_fix`, `show_fix_s` | Hiện ô *Hiểu là* sau khi dịch (`true`), số giây hiện (4). |
| `box_width`, `beep` | Bề rộng ô nhập; bật/tắt tiếng beep. |

Sửa file xong tự nạp lại sau ~1 giây, không cần khởi động lại.

## Lưu ý EVKey / Unikey

- Thêm `VALORANT-Win64-Shipping.exe` vào **danh sách loại trừ** của EVKey để bộ gõ không can thiệp khi đang trong game.
- Nên thêm cả `QuickTranslate.exe` (hoặc `pythonw.exe`) vào danh sách loại trừ, nếu không Telex sẽ biến `mas` → `má`, `aa` → `â` ngay trong ô nhập. Gõ có dấu thì app vẫn dịch được.

## Anti-cheat (Riot Vanguard)

- App **không** bơm phím (`SendInput`, `pyautogui`, `keyboard.Controller`), không đọc/ghi bộ nhớ, không inject, không vẽ overlay vào tiến trình game.
- App chỉ dùng hook bàn phím toàn cục của `pynput` để **nghe** phím kích hoạt, hiện một cửa sổ riêng và ghi Clipboard.
- Không có công cụ bên thứ ba nào được Riot bảo đảm; dùng theo cân nhắc của bạn.

## Xử lý sự cố

- **Ô nhập hiện nhưng chưa nhận phím:** Windows đôi khi chặn cửa sổ nền chiếm focus; click vào ô một lần.
- **Bấm 2 lần Right Alt không ra:** thử `"trigger_key": "alt_r"`, hoặc dùng *Đổi phím tắt* để app tự nhận đúng tên phím.
- **`Loi: timeout`:** tăng `timeout` hoặc đổi model nhanh hơn. Bấm `Enter` để thử lại.
- **Chạy game bằng quyền Admin:** app cũng phải chạy Admin mới nghe được phím khi game đang focus.

## Đóng góp

Dự án còn nhiều chỗ chưa hoàn thiện, mọi đóng góp đều được chào đón!

- **Báo lỗi / đề xuất:** mở [Issue](https://github.com/davik30062005/ValoQuickTranslate/issues), ghi rõ câu đã gõ, kết quả nhận được và kết quả mong muốn. **Đừng dán API key** vào issue.
- **Gửi code:** fork repo, tạo nhánh mới, commit rồi mở Pull Request mô tả ngắn thay đổi và cách đã thử.

Những việc đang cần giúp:

- Thêm nhà cung cấp dịch không cần key (ví dụ Google Dịch).
- Cải thiện khôi phục dấu cho teencode, viết tắt và lỗi Telex/VNI.
- Thêm ngôn ngữ dịch mới.
- Viết hướng dẫn bằng tiếng Anh.

## Giấy phép

Phát hành theo giấy phép [MIT](LICENSE).
