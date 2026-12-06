NOORANI CLASS — LONG VIDEO 001 ASSEMBLY BUNDLE
Topic: اسلامی سال کے بارہ مہینے
Target: approximately 2 minutes | Horizontal 16:9 | 1920x1080 | 24 fps

IMPORTANT: This bundle assembles the 15 clips already supplied and approved in this conversation. It does not require Google Flow regeneration.

SCENE ORDER (15 clips)
01 Introduction
02 Muharram — محرم
03 Safar — صفر
04 Rabi al-Awwal — ربیع الاول
05 Rabi al-Thani — ربیع الثانی
06 Jumada al-Awwal — جمادی الاول
07 Jumada al-Thani — جمادی الثانی
08 Rajab — رجب
09 Sha'ban — شعبان
10 Ramadan — رمضان
11 Shawwal — شوال
12 Dhul Qa'dah — ذوالقعدہ
13 Dhul Hijjah — ذوالحجہ
14 Twelve-month recap board
15 Ending

VISUAL RULES
- No bottom subtitles are rendered by this long-video renderer.
- Each month name appears alone, in large golden Urdu lettering at screen centre, timed to the student's answer.
- The recap uses a 3-column x 4-row Urdu month grid on the supplied blank green board.
- The existing Rabi al-Thani clip has a baked-in bottom caption; the renderer applies a localized FFmpeg delogo cleanup to that region. Review this section carefully in the final MP4.
- Original Flow audio is replaced by Naqi/Ahmad Eleven v4 voices and a soft original ambience bed.

VOICES
Ustad / Naqi: L1f58R08RFtEqY28c3BT
Student / Ahmad: 3T5Zbv3ekfwIvj6wyRNC
Uses the existing ELEVENLABS_API_KEY GitHub Actions secret. Never paste the secret into files.

INSTALL
1. Extract this ZIP into the repository root:
   C:\Users\USER\Downloads\islamic-anime-factory-episode003-clean
2. In PowerShell run:
   cd "C:\Users\USER\Downloads\islamic-anime-factory-episode003-clean"
   python scripts/render_long_video_001.py --validate-only
3. If validation succeeds, stage only these paths:
   git add episodes/long-video-001 scripts/render_long_video_001.py .github/workflows/render-long-video-001.yml README-LONG-VIDEO-001.txt
   git diff --cached --check
   git status --short
4. Commit and push:
   git commit -m "Add Noorani Class long video 001 Islamic months production"
   git push origin main
5. On GitHub open Actions and run:
   Render Noorani Class — Long Video 001 (Islamic Months)
   Branch: main

OUTPUT
GitHub Actions uploads Noorani-Class-Long-Video-001-Islamic-Months containing the final MP4, exact voice timing report, metadata and contact sheet.

CREDIT NOTE
TTS calls are made only when the workflow is manually started. The workflow caches raw timestamped audio so a later retry can reuse successfully generated scene audio. The workflow may stop if any line cannot fit its reviewed mouth window within a safe speed range; it will not force unnatural speech.


TIMING PREFLIGHT (added by the fix bundle)
The workflow first requests/caches timestamped audio for every dialogue scene, then checks every line against the 1.24x natural-speed ceiling. It lists all timing failures before starting any video render. Once the windows are adjusted, the cached audio is reused on the next run.
