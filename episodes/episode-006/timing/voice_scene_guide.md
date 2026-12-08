# Episode 006 — Voice-locked scene timing

**والدین سے اچھا سلوک کیسے کریں؟**
Measured sequence duration: 50.00s (target: 50.00s)

All mouth windows below come from generated ElevenLabs timestamps. Only the named character moves their mouth; listeners stay silent.

## scene-01 — کھیل میں مصروف محمد علی
Scene duration: 8.00s | Audio: 6.24s
Warm family living room. Mohammad Ali plays with toys on a rug. Ammi stands near the dining table and gently asks him for help. During Ammi's line only Ammi speaks; Mohammad Ali listens with his mouth closed. During Mohammad Ali's reply he looks toward Ammi and speaks; Ammi listens silently.

**Ammi — V01**
- V01-P1 (0.350–2.030s): محمد علی بیٹا، [character_aligned]
- V01-P2 (2.110–3.710s): ذرا میری مدد کرو گے؟ [character_aligned]

**Mohammad Ali — V02**
- V02-P1 (3.710–5.310s): امی، ابھی نہیں! [character_aligned]
- V02-P2 (5.350–6.670s): میں کھیل رہا ہوں۔ [character_aligned]

## scene-02 — امی ابو کی مصروفیت
Scene duration: 7.00s | Audio: 4.16s
Abu enters, notices Ammi preparing the dining table and offers to help. Abu is the only speaking character; Ammi listens and reacts silently.

**Abu — V03**
- V03-P1 (0.350–2.990s): آج تو امی بہت کام کر رہی ہیں، [character_aligned]
- V03-P2 (3.070–4.590s): میں بھی مدد کرتا ہوں۔ [character_aligned]

## scene-03 — محمد علی کو احساس ہوتا ہے
Scene duration: 8.00s | Audio: 4.72s
Mohammad Ali looks from his toys to his busy parents, pauses thoughtfully, and realizes he should help. Mohammad Ali speaks; both parents remain silent listeners.

**Mohammad Ali — V04**
- V04-P1 (0.350–3.150s): امی ابو دونوں کام کر رہے ہیں۔ [character_aligned]
- V04-P2 (3.230–5.150s): مجھے بھی ان کی مدد کرنی چاہیے! [character_aligned]

## scene-04 — مدد اور خوشی
Scene duration: 8.00s | Audio: 5.76s
Mohammad Ali puts away toys, helps set the table and hands Abu his book. Mohammad Ali speaks first; Ammi replies proudly. During each line, the other characters keep their mouths closed and react silently.

**Mohammad Ali — V05**
- V05-P1 (0.350–2.110s): امی، یہ لیجیے! [character_aligned]
- V05-P2 (2.230–4.750s): ابو، میں آپ کی بھی مدد کرتا ہوں۔ [character_aligned]

**Ammi — V06**
- V06-P1 (4.750–6.190s): شاباش بیٹا! [character_aligned]

## scene-05 — پیارا سا گیت
Scene duration: 12.00s | Audio: 10.00s
The family shares a happy moment. Mohammad Ali performs the approved four-line refrain himself. Both parents listen warmly. Mohammad Ali is the only singer; no parent lip-sync and no narrator.

**Mohammad Ali — SONG-01**
- S01 (0.430–2.750s): امی ابو کا رکھوں خیال، [character_aligned]
- S02 (2.830–5.310s): ان کی خدمت، نیک عمل۔ [character_aligned]
- S03 (5.390–7.790s): نرم زباں اور پیاری بات، [character_aligned]
- S04 (7.830–10.350s): خوشیوں سے بھر جائے ہر دن رات! [character_aligned]

**Measured Flow clip split plan:**
- scene-05A: 0.000–5.350s (5.350s); phrases S01, S02. Ends in the measured pause after S02, before S03 begins.
- scene-05B: 5.350–12.000s (6.650s); phrases S03, S04. Begins in the measured pause before S03; continue Mohammad Ali singing.

## scene-06 — سبق اور اختتام
Scene duration: 7.00s | Audio: 2.24s
Mohammad Ali lovingly hugs both parents and says his final promise. After the line finishes, all three hold the embrace silently. Add the end card later in editing, not inside Flow footage.

**Mohammad Ali — V07**
- V07-P1 (0.350–1.150s): میں ہمیشہ [character_aligned]
- V07-P2 (1.230–2.670s): آپ کی عزت کروں گا! [character_aligned]

## Lip-sync rules
- Start mouth movement at the measured phrase start and stop at its measured end.
- Close the speaking character's mouth after the line ends.
- Never animate listeners as speaking during another character's line.
- During the song, Mohammad Ali is the only singer; both parents listen silently.
- Add titles, captions and the end card in editing, not inside Flow footage.
- Do not create final Flow prompts until the generated audio has been listened to and approved.
