# project_state — ValoQuickTranslate

| Muc | Gia tri |
|---|---|
| Entry | main.py (tkinter + pynput + pystray), build: build_exe.bat / QuickTranslate.spec |
| Provider | anthropic (claude-haiku-5-5) / openai / gemini (OpenAI-compat, GEMINI_BASE_URL, `reasoning_effort` mac dinh low) |
| Ngon ngu dich (`target_lang`) | en, zh (gian the), id, ko — dict `LANGS`, `LANG_NOTES`, `lang_of()` |
| Prompt | PROMPT_BASE `{LANG}`, `build_prompt(lang)`. Output `<fix>VI co dau</fix><en>dich</en>`; `<fix>` bi bo trong extract_english. Da bo che do game/style (2026-12-15). Thinking adaptive + `think_effort` (mac dinh medium, ~1.7s; "off" de tat) |
| Dich nguoc | REVERSE_PROMPT: moi ngon ngu -> VI, phim `reverse_key` (ctrl_r) |
| Giong noi | Giu `voice_key` (shift_r) -> sounddevice ghi 16kHz -> Groq `whisper-large-v3-turbo` (OpenAI SDK, `voice_base_url`) -> translate() -> Clipboard. HUD Toplevel WS_EX_NOACTIVATE, bat/tat bang ShowWindow/SetWindowPos (khong lay focus game). Loc im lang (RMS<120) + cau Whisper bia |
| Tray | Ngon ngu dich (radio), Kieu dich, Dich giong noi (bat/tat), Doi phim tat, config, autostart, Thoat |
| Ban dang chay | QuickTranslate\QuickTranslate.exe (2026-12-15 19:34, + Telex/VNI, tu dien rieng, hoc tu cau sua) |
| vn_assist.py | decode_typing (Telex/VNI, chac chan: dd/j/>=2 dau hieu; 1 dau hieu chi khi cau co tu chac chan), UserDict (user_dict.json), Learned (learned.json, toi da 500, lay 4 cau gan giong theo tu+bigram) |
| Ghi chu gui AI | `<notes>` (tu dien + cau da sua) dat truoc `<vi>` trong user message; system prompt giu co dinh |
| UI sua | Dich xong -> HUD "Hieu la" (show_fix_s=4). O nhap trong + Tab (trong 5 phut) -> dien cau AI hieu -> sua -> Enter -> LEARNED.add |
| STT du phong | transcribe(): Groq loi (tru NoSpeech) -> gemini_transcribe (OpenAI-compat chat + input_audio wav, model gemini-flash-lite-latest ~2-4s; flash-latest timeout, 3-flash-preview cham + tu dich). Key: gemini_api_key / GEMINI_API_KEY |
| Chua lam | Google Dich (chua chon phuong an) |
