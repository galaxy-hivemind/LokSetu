# Phone line: LokSetu for people without a smartphone

A villager on any basic phone calls one number. A voice assistant speaks Marathi, Hindi or English, listens to the problem, reads back what it understood, files the complaint, and gives a complaint number and a secret code. No app, no internet, no literacy needed.

## What the caller experiences

1. **Language.** "Press 1 for Marathi, 2 for Hindi, 3 for English."
2. **Menu.** Press 1 for a new complaint, 2 to check an earlier one.
3. **New complaint.** After the beep, speak the problem and the village and taluka, then press `#`. If something is missing (usually the taluka) the assistant asks, and listens again.
4. **Read-back.** "I understood: potholes, in Ardhapur. Press 1 to submit, 2 to say it again." Nothing is filed until the caller presses 1.
5. **Receipt.** The complaint number and a six-digit secret code are spoken digit by digit, twice.
6. **Checking later.** Press 2 at the menu, enter the six-digit complaint number and the six-digit code, and hear the status. If the department says it is solved, the caller presses 1 (solved) or 2 (not solved: the case is reopened and escalated).
7. **LokSetu calls back.** When an officer (or the department's work-completed callback) marks the work finished, LokSetu rings the number the complaint came from: "The department says the work is finished." The caller presses 1 (solved: the case closes) or 2 (not solved: reopened and escalated). If an officer closes the case directly instead, LokSetu calls too: "The officer has closed it as resolved." Pressing 1 records that the caller agrees; 2 reopens and escalates it. The AI only asks; the case closes on the caller's key press. The call is logged as an `AI_SYSTEM` action (`phone_callback`) and shown on the citizen timeline.

The six digits spoken on the call are enough to track the complaint on the website too: `000042`, `42` and `LS-2026-000042` all find the same complaint (with its access code).

## How it fits the rest of LokSetu

- The same intake agent, policy gate and routing as the website. A sensitive complaint is still held for a person (rule P1) and the caller is told an officer will look at it personally. The AI never rejects or closes a case.
- Phone complaints appear in the officer queue like any other, marked "Filed by phone call". The caller's number is stored as the contact, protected by the same identity-hiding rules.
- Phone codes are numeric (a keypad has no letters).
- Everything is audited under `AI_SYSTEM` and traced in Langfuse as `intake-complaint` and `submit-grievance`, with a `call-<id>` session id.

## Safeguards

| Risk | What stops it |
|---|---|
| Someone fakes a call to the webhook | Every webhook must carry a valid `X-Twilio-Signature` (HMAC of the URL and fields with your auth token). Without the token set, the line is off. |
| The audio endpoint used as a free voice service | Spoken-prompt URLs are signed and expire after an hour. |
| Fetching a "recording" from an attacker's server | Recordings are fetched only from `https://api.twilio.com`. |
| Voice data kept | Each recording is deleted at the provider as soon as it is transcribed. Only the text is kept. |
| Cost abuse | At most 8 calls per caller per hour and 4 recordings per call (both configurable). |
| Guessing someone's complaint | Status needs the complaint number AND its code, three tries per call, with a per-caller lockout. |
| The caller's number | Stored only as the complaint contact. Call sessions keep a keyed hash, never the number. |

## Trying it without a phone number: the browser phone

`/phone-demo` on the website is a keypad phone that calls this same line from the browser. It needs no number, no account and no cost. It is how to demo the phone experience, and how to test it, when no telephone provider is set up.

- It is not a second implementation. `POST /telephony/sim/start` and `/telephony/sim/step` (`backend/app/api/phone_sim.py`) run the very handlers a Twilio webhook reaches, so the menu, the Marathi/Hindi/English voice, intake, policy gate and sensitive-case rules are identical.
- It replaces only the provider: the page plays the prompts, shows the keypad (keys on a computer keyboard work too) and records the microphone, ending on `#`, the Done button, a few seconds of silence, or 29 seconds. 29 because Sarvam speech-to-text takes at most 30 seconds per request.
- Safeguards: a per-IP rate limit, a server-made call id that must start with `SIM` (so it can never drive a real provider call), a fixed list of steps, audio capped at 5 MB, and a pseudonymous caller id that is never stored as a contact.
- Complaints filed this way are real cases in the same queue, marked as filed by phone.
- A real number only has to point at `/telephony/voice`; nothing in the page changes.

In the browser phone, the call-back rings the same browser the complaint was filed from (it keeps a random device id in local storage). Keep `/phone-demo` open, mark the case resolved in the officer portal, and within a few seconds the phone rings.

## Setting it up (Twilio)

You need a phone number and about ten minutes. This is the one step that needs your own account and payment, so it is yours to do.

1. Create a Twilio account and buy a **voice-capable number**. Indian numbers need a regulatory bundle (business identity documents) and take days to approve. For a demo, a US number works: you call it from any phone. On a trial account, anyone can call your number, but callers first hear a short trial-account message and must press a key; upgrading removes it.
2. In the number's settings, under **Voice Configuration > A call comes in**, choose **Webhook**, method **HTTP POST**, and enter your API address plus `/telephony/voice`:

   ```
   https://loksetu-api.vercel.app/telephony/voice
   ```

3. On the API project set three variables, then redeploy:

   | Variable | Value |
   |---|---|
   | `TWILIO_ACCOUNT_SID` | Account SID (starts `AC`), from the Twilio console |
   | `TWILIO_AUTH_TOKEN` | Auth Token, from the same page. A secret: enter it only in your terminal or Vercel settings |
   | `PUBLIC_API_URL` | The API address exactly as used in step 2, with no trailing slash |
   | `TWILIO_PHONE_NUMBER` | Optional: your Twilio number in `+1...` form. Needed only for LokSetu to call citizens back when work is finished |

   `SARVAM_API_KEY` (already set) provides the voice and the speech recognition.
4. Optional: set `NEXT_PUBLIC_HELPLINE_NUMBER` on the **web** project (for example `+1 555 010 0100`) and redeploy it. The home page and the citizen sign-in page then show the number.
5. Call the number.

If the URL in Twilio differs from `PUBLIC_API_URL` even by a slash, every call fails the signature check (403 in the Twilio debugger).

### Using an Indian provider instead

Exotel, Knowlarity, MyOperator and others give Indian numbers (including toll-free 1800 numbers) after KYC and DLT registration. They use their own call-flow formats, so only `app/telephony.py` and `app/api/telephony.py` would change; the agent, policy, database and tests stay as they are.

## Known limits

- Phone audio is 8 kHz, so recognition is a little less accurate than the browser microphone. The read-back and confirmation step exists for exactly this.
- Twilio waits about 15 seconds for each webhook. Transcription plus the AI normally finishes in 4 to 8 seconds; if it ever does not, the caller hears a "please call again" message rather than silence.
- The flow is covered by automated tests that replay correctly signed webhooks (`backend/tests/test_telephony.py`). It has not yet been run against a real phone number.
