import PageShell from '../components/site/PageShell';
import { PageHero } from '../components/site/ui';
import { useWindowSize } from '../hooks/useWindowSize';
import LegalDoc, { type LegalSection } from '../components/legal/LegalDoc';
import { COOKIE_CHOICES_EVENT } from '../components/legal/CookieBar';

/**
 * The published Privacy Policy.
 *
 * Text finalised with counsel's draft of 30 July 2026, corrected against the
 * application as built (see the alignment brief of 19 September 2026) and
 * updated for the changes since (AI routing, memory store location, the
 * feedback form, long-term memory of every chat exchange, the password
 * floor). Processors are named by category, with the named list available
 * on request — a business decision of 28 September 2026.
 *
 * 25 October 2026: updated for the weekly-report analysis (every voice note
 * of the week read in full, a stored per-day evidence sheet, the previous
 * report fed into the next week and into chat), emotion analysis of the
 * whole transcript, and the redesigned emails (subject and reading written
 * from your note, the previous day's emotion score quoted, the evening note
 * timed to when you usually record, a weekly-review note, and the record of
 * which lines you were sent).
 *
 * 21 December 2026: updated for trying the mentor before sign-up (a guest
 * preview with a temporary record, erased after seven days if unclaimed),
 * measurement — cookieless page analytics, and the Meta Pixel loaded only
 * after the visitor allows it in the cookie bar — the one "your week is
 * waiting" email sent the morning after a draft is left unlocked, push
 * notifications from the Android app, and the new local-storage keys. The
 * earlier statement that the site had no analytics or pixels was true when
 * written and is no longer; this version says what runs.
 *
 * POLICY_VERSION must match CONSENT_POLICY_VERSION in the backend. Bumping it
 * asks every user to accept the new policy on their next sign-in, so change
 * it only when the substance changes.
 *
 * Still to fill when known (wording below is honest in the meantime):
 *   - ICO registration number (section "UK data protection registration")
 *   - EU representative (section "Contact")
 *   - Northflank region: detected as Singapore (Google Cloud) — confirm
 *   - Log retention periods on Northflank and Vercel
 */
const POLICY_VERSION = '2026-12-21';
const LAST_UPDATED = '21 December 2026';

const SECTIONS: LegalSection[] = [
  { id: 'introduction', h: 'Introduction', blocks: [
    { t: 'p', text: 'This Privacy Policy explains how JUNE64 Ltd ("we", "our", "us") collects, uses and protects personal data when you use Feelivate at feelivate.com, or the Feelivate Android app where it is available (together, the "Service"). "You" means the person using the Service.' },
    { t: 'p', text: 'Feelivate is an AI accountability partner: you tell it what you want to achieve, it builds you a locked 7-day plan, and it keeps you to it with daily emails, check-ins, streaks and weekly reports. You can try the first step — your goal, four questions and a draft week — on the home page before you create an account; see "Trying Feelivate without an account".' },
    { t: 'p', text: 'Some of what you write here — your journal entries, your voice notes, the emotion labels we derive from them — says something about your mental wellbeing. Under EU and UK law that is special category data, and it gets the highest level of protection. This policy explains exactly what we collect, why we are legally allowed to, who else sees it, and what you can make us do about it.' },
    { t: 'p', text: 'If you do not agree with this policy, please do not use the Service. If you have any questions or concerns, contact us at [info@june64.com](mailto:info@june64.com).' },
  ] },

  { id: 'who-we-are', h: 'Who we are (data controller)', blocks: [
    { t: 'table', head: ['', ''], rows: [
      ['Controller', 'JUNE64 Limited'],
      ['Registered address', '124–128 City Road, London, England'],
      ['Company number', '16436481'],
      ['Product', 'Feelivate (feelivate.com, and the Feelivate Android app)'],
      ['Privacy contact', '[info@june64.com](mailto:info@june64.com)'],
    ] },
    { t: 'h3', text: 'Data Protection Officer' },
    { t: 'p', text: 'We have not appointed a Data Protection Officer, as we are not currently required to do so under Article 37 of the GDPR. We will appoint a DPO and update this policy if that changes.' },
  ] },

  { id: 'guest-preview', h: 'Trying Feelivate without an account', blocks: [
    { t: 'p', text: 'The home page lets you try the mentor before you sign up: you type a goal, answer its questions, and it builds you a draft week. The theme and the first two days are shown; the rest appears once you create an account.' },
    { t: 'h3', text: 'What happens behind it' },
    { t: 'ul', items: [
      'To build the draft we create a **temporary guest record** on our server: a random identifier, the IP address of your device, your timezone, and the conversation — your goal, your answers and the draft plan. It has no email address, no name and no password. A sign-in token for it is kept in your browser\'s local storage for 24 hours so the preview survives a reload.',
      'The conversation goes to the same AI providers, with the same safety screening, as a signed-in chat (see "AI processing"). **Please do not put health information into the preview.** We ask for your explicit consent to process wellbeing data at sign-up, not before; anything you type in the preview is used only to build the draft.',
      'The IP address is kept with the guest record to prevent abuse of the free preview and, if we ever switch a fair-use limit on, to apply it per device. It is used for nothing else.',
      '**If you create an account** (by email or Google) from the preview, the guest record is merged into your new account: the conversation and the draft become yours, the guest record is deleted, and from that moment everything in this policy applies to them as to any other content of yours. Your consent, collected at sign-up, is recorded before the merge.',
      '**If you do not**, the guest record and everything in it is erased automatically seven days after it was created. You can ask us to erase it sooner at [info@june64.com](mailto:info@june64.com) — tell us roughly when you tried and what the goal was, as there is nothing else to identify it by.',
      'Guests never receive email or any other message from us; there is no address to send to.',
    ] },
    { t: 'h3', text: 'Legal basis' },
    { t: 'p', text: 'Building the draft is a step you asked for before entering into a contract with us — Art 6(1)(b). Keeping the IP address and screening the conversation for safety and misuse is our legitimate interest in keeping the preview free and safe — Art 6(1)(f).' },
    { t: 'p', text: 'The preview is for adults only, like the rest of the Service.' },
  ] },

  { id: 'what-we-collect', h: 'What we collect', blocks: [
    { t: 'h3', text: 'Information you give us' },
    { t: 'table', head: ['Data', 'Where it comes from', 'Legal basis'], rows: [
      ['Email address and password (stored only as an Argon2 hash); your name, if you choose to add one', 'Sign-up form, or Google sign-in (which gives us your email address and basic profile)', 'Art 6(1)(b) – contract performance'],
      ['Your goals, focus and vision', 'Chat with the mentor, or the goal box on the home page', 'Art 6(1)(b) – contract performance'],
      ['Chat messages with the AI mentor', 'Chat', 'Art 6(1)(b) – contract performance'],
      ['Weekly plans, tasks and completion status; the day you choose for a week to begin', 'Generated from your chat, updated by you; the start-day choice you make when setting up a goal or locking a week', 'Art 6(1)(b) – contract performance'],
      ['Daily check-ins (which days you marked done; a day you did not mark counts as missed) and any note you add; the reason you choose when a day is missed', 'Check-in; the recovery card after a missed day', 'Art 6(1)(a) – consent'],
      ['The reason you give for your goal (your "why"), which the mentor may quote back to you at weak moments', 'Chat with the mentor', 'Art 6(1)(a) + Art 9(2)(a) – explicit consent'],
      ['Voice notes and the text transcripts made from them; mood check-ins recorded between weeks', 'Voice journal', 'Art 6(1)(a) + Art 9(2)(a) – explicit consent'],
      ['Notification email address, preferred send time and timezone', 'Notification settings', 'Art 6(1)(a) – consent'],
      ['In the Android app: a push-notification token for your phone, which notification kinds you have switched on, and the dates the last notifications went out', 'The app, when you allow notifications', 'Art 6(1)(a) – consent (the switch in the app)'],
      ['Feedback: short questions we ask at a few moments — after your first plan (does it fit), after a voice note (how today\'s task went), after a second change to a draft (what was off), and the fuller form from the side tab, when you leave, at logout or after your first weekly report (how you would feel if Feelivate went away, what you liked, what was confusing, what almost made you quit, whether something broke) — plus any free text you add, and whether we may email you about it. From the daily task email: a 👍/👎 on whether that day\'s task was clear. With each answer we record where you were in the app: your goal, week and plan day, streak, days active, device type, and which prompt asked. Visitors without an account may leave an email address if they want a reply', 'Feedback prompts in the app, the side tab, and links in the daily task email', 'Art 6(1)(f) – legitimate interests (improving the service); an email address you choose to leave – Art 6(1)(a) consent'],
      ['Anything you write to us', 'Contact form, support email', 'Art 6(1)(b) / Art 6(1)(f) – responding to you'],
    ] },
    { t: 'h3', text: 'Information the Service derives from what you give it' },
    { t: 'ul', items: [
      'An emotion label and a 1–10 score, with a one-line summary, for each journal entry and mood check-in — produced by our AI from the whole transcript text, and nothing else.',
      'Weekly reports: a per-day breakdown, a mood timeline, the week\'s dominant emotion and coaching text, generated by our AI. Since 25 October 2026 each report is written in two steps and we keep the first with it: an "evidence sheet" that records, for each day of the week, what you said in short, what you did, how you felt and why, one line of yours, the friction and the win, plus the week\'s arc, recurring threads, contradictions and what you need next. Lines shown as your own words are checked against your transcripts before they appear.',
      'Your streak and "shield" counts.',
      'The time of day you usually record your voice note — the median of your last ten — used only to send the evening email about half an hour before it.',
      'A short record of which email lines you were sent recently (so none repeats within two weeks), which weekly-review notes have already gone out, and whether the one "your week is waiting" note has been sent for a draft.',
      'Long-term memory: each exchange with the mentor (your message and its reply) is stored together with an AI-generated numerical representation ("embedding") so the mentor can recall what you told it in earlier weeks.',
      'Step-by-step guides for a day\'s task, generated when you tap "How do I do this?" and kept so they open instantly next time.',
    ] },
    { t: 'p', text: 'Derived data shares the legal basis of the data it is derived from.' },
    { t: 'h3', text: 'Special category data (GDPR Art 9 / UK GDPR Art 9)' },
    { t: 'p', text: 'Your journal entries, voice transcripts, mood check-ins, and the emotion label and score (for example "stressed", 4/10) that our AI derives from them can reveal information about your mental and emotional health. We treat all of this as data concerning health – a special category of personal data under Article 9 of the GDPR and UK GDPR. We treat the reason you give for your goal and the reason a day was missed with the same care.' },
    { t: 'p', text: 'We only process this data with your explicit consent:' },
    { t: 'ul', items: [
      'collected as its own separate, unticked checkbox at sign-up;',
      'never bundled with any other consent or terms;',
      'withdrawable at any time (see "Your rights").',
    ] },
    { t: 'p', text: '**What we do with your voice.** Your recording is converted to text and the audio is immediately discarded. Only the text transcript is analysed for emotion — the whole of it, not a summary or an excerpt. We do not extract or process tone, pitch, prosody, voiceprints or any other acoustic characteristic, and we never use your voice to identify you.' },
    { t: 'h3', text: 'Information we collect automatically' },
    { t: 'table', head: ['Data', 'Purpose', 'Legal basis'], rows: [
      ['IP address', 'Security and abuse prevention, as evidence of when you gave consent, and — for a guest preview — kept with the temporary record (see above)', 'Art 6(1)(f) – legitimate interests (security)'],
      ['Browser and device information (a shortened "user agent" string)', 'Evidence of consent; context for feedback you send; troubleshooting', 'Art 6(1)(f) – legitimate interests (security and service improvement)'],
      ['Your timezone (read from your browser)', 'Sending your daily email at the right local time; building a draft week for the right day', 'Art 6(1)(b) – contract performance'],
      ['Page views and a handful of funnel events on the website — a "start free" button pressed, a goal typed on the home page, a draft built, an account created, a sign-in, a plan built, a plan locked — with where on the page it happened and the week number, never your goal, messages, name or email', 'Knowing whether the website works: how many visitors reach each step', 'Art 6(1)(f) – legitimate interests (see "Analytics and advertising" — this tool is cookieless)'],
      ['The same page views and events reported to Meta, with your IP address, browser information and Meta\'s `_fbp` cookie — only if you allow it in the cookie bar', 'Measuring the ads we run on Meta\'s platforms and showing them to people likelier to want Feelivate', 'Art 6(1)(a) – consent (the cookie bar; withdrawable any time)'],
      ['Service logs (timestamps, endpoints, error traces)', 'Keeping the service running', 'Art 6(1)(f) – legitimate interests (service reliability)'],
    ] },
    { t: 'p', text: '**About our logs.** We redact known identifiers (such as email addresses) from our logs, and we do not write your chat messages or journal text into them. Logs are held on our hosting platforms for a limited period set by those platforms and then deleted.' },
    { t: 'h3', text: 'What we do not collect' },
    { t: 'ul', items: [
      '**Voice recordings.** We do not store your voice recordings. The audio is transcribed and discarded in the same request; only the transcript is saved.',
      '**Session recordings, fingerprinting, data brokers.** No session recorders, no fingerprinting, no purchased data, and no advertising network other than the one measurement pixel described under "Analytics and advertising", which runs only with your consent.',
      '**Your content for measurement.** Neither measurement tool ever receives your goal, your messages, your journal, your name or your email address. They see counts and page addresses.',
      '**Payment details.** Feelivate is free; we hold no card or payment information.',
      '**Children\'s data.** We do not knowingly collect data from anyone under 18 (see "Children").',
    ] },
    { t: 'h3', text: 'Lawful basis summary (GDPR Art 6 / UK GDPR Art 6)' },
    { t: 'table', head: ['Purpose', 'Legal basis'], rows: [
      ['Building a draft week for a visitor who has not signed up (the guest preview)', 'Art 6(1)(b) – steps taken at your request before a contract'],
      ['Creating and running your account, authenticating you', 'Art 6(1)(b) – contract performance'],
      ['Generating weekly plans, tasks, streaks and weekly reports', 'Art 6(1)(b) – contract performance'],
      ['Remembering your conversations across weeks (long-term memory)', 'Art 6(1)(b) – contract performance'],
      ['Sending your morning email at your chosen time (today\'s task; what your mentor read in the previous evening\'s voice note, quoting your own words; a subject line written from that note; your streak and the week\'s done and missed days; and, on some days, the emotion label or score from that note), one evening note when the day\'s voice note is still missing — sent about half an hour before the time you usually record, or at 8:30 pm if we do not know it yet — the recovery email after a missed day within the current week, short countdown notes on the days before a week you scheduled to start later, and a note when a weekly review is ready', 'Art 6(1)(a) – consent (withdrawable any time)'],
      ['Sending one email, at 9 am your time on the morning after you build a plan and leave it unlocked, to the address you signed up with — once per draft, never for a draft older than ten days, and whether or not task emails are on', 'Art 6(1)(f) – legitimate interests (a service message about something you just did; see the assessment below)'],
      ['Push notifications from the Android app (morning task, evening note, weekly review, recovery, countdown)', 'Art 6(1)(a) – consent (the notification switch in the app)'],
      ['Syncing your plan to Google Calendar (optional)', 'Art 6(1)(a) – consent'],
      ['Processing journals, voice transcripts, mood check-ins and emotion logs', 'Art 6(1)(a) + Art 9(2)(a) – explicit consent'],
      ['Screening messages for safety (crisis language) and misuse', 'Art 6(1)(f) – legitimate interests (safety)'],
      ['Keeping the service secure, preventing abuse', 'Art 6(1)(f) – legitimate interests'],
      ['Counting visits and funnel steps on the website (cookieless)', 'Art 6(1)(f) – legitimate interests'],
      ['Measuring our Meta ads with the Meta Pixel', 'Art 6(1)(a) – consent (the cookie bar)'],
      ['Fixing bugs, improving the product, and reading your feedback', 'Art 6(1)(f) – legitimate interests'],
      ['Responding to your emails and support requests', 'Art 6(1)(b) / Art 6(1)(f)'],
      ['Keeping records of consent', 'Art 6(1)(c) – legal obligation'],
    ] },
    { t: 'h3', text: 'Legitimate interests assessment (Art 6(1)(f))' },
    { t: 'p', text: 'Where we rely on legitimate interests, we have conducted a balancing test and concluded that our interests do not override your rights and freedoms:' },
    { t: 'table', head: ['Interest', 'Why we need it', 'Why it does not override your rights'], rows: [
      ['Security and abuse prevention', 'To protect your account and our systems, and to keep the free preview from being abused', 'Logs are redacted, data is minimised, and we use the least intrusive means'],
      ['Safety screening', 'To pause coaching and show help when a message suggests you may be at risk, and to refuse misuse', 'Only the message being sent is checked; no risk flag or profile is stored'],
      ['The "your week is waiting" email', 'Most people who build a plan and leave without locking it never come back; one note the next morning is the least we can do for something you spent ten minutes on', 'Exactly one email per draft, about your own draft, with nothing else in it; it stops the moment you lock or replace the plan, and you can tell us never to send it'],
      ['Counting visits (cookieless analytics)', 'To know whether the website works at all — how many visitors reach each step', 'No cookie, no identifier that lasts beyond the day, no content; counts only'],
      ['Service improvement', 'To fix bugs, keep the service running and act on feedback', 'We do not use your personal content for this beyond the feedback you chose to send'],
      ['Responding to support requests', 'To answer your questions', 'We only use your data for the specific request you made'],
    ] },
    { t: 'p', text: 'You have the right to object to processing based on legitimate interests (see "Your rights").' },
  ] },

  { id: 'why-we-process', h: 'Why we process it, and our legal basis', blocks: [
    { t: 'p', text: 'We have set out the specific legal basis for each processing activity in "What we collect" above. In short:' },
    { t: 'ul', items: [
      '**Contract (Art 6(1)(b)).** We process your data to provide the service you signed up for – creating your account, generating plans, remembering your conversations, and sending your notifications – and, before that, to build the draft week you asked for on the home page.',
      '**Consent (Art 6(1)(a) / Art 9(2)(a)).** We process your journal entries, voice transcripts, mood check-ins and emotion scores only with your explicit consent, collected separately at sign-up. Task emails, push notifications, Calendar sync and the Meta Pixel each run only on a consent you can withdraw. See "Your rights".',
      '**Legitimate interests (Art 6(1)(f)).** We process certain data for security, abuse prevention, safety screening, cookieless visit counting, the one "your week is waiting" email and service improvement. We have balanced these interests against your rights – see the assessment above.',
      '**Legal obligation (Art 6(1)(c)).** We retain records of consent as required by law.',
    ] },
    { t: 'h3', text: 'Your rights in relation to our legal bases' },
    { t: 'p', text: 'If we rely on your consent: you can withdraw it at any time; withdrawal is as easy as it was to give; and withdrawal does not make our earlier processing unlawful, but it stops us from processing your data for that purpose going forward.' },
    { t: 'p', text: 'If we rely on legitimate interests: we have weighed our interests against your rights and concluded they do not override them, and you have the right to object to this processing at any time.' },
    { t: 'h3', text: 'What we never do' },
    { t: 'p', text: 'We never sell your personal data. We never use your content — goals, messages, journals, reports — for advertising, and the measurement pixel, when you allow it, never receives any of it.' },
  ] },

  { id: 'ai-processing', h: 'AI processing', blocks: [
    { t: 'p', text: 'Feelivate is an AI product. Here is what that means for you.' },
    { t: 'h3', text: 'You are talking to an AI, not a person' },
    { t: 'p', text: 'The mentor is a large language model. It will tell you so if you ask.' },
    { t: 'h3', text: 'Your data is sent to AI providers outside the EU and UK' },
    { t: 'p', text: 'When you chat (including in the guest preview), record a voice note, or we generate your plan, report or daily email, your content is sent to our AI providers for processing:' },
    { t: 'ul', items: [
      '**Our AI model providers (United States)** – generate the mentor\'s chat replies, your plans, your weekly reports and the text of your daily emails, and step in for emotion analysis when the provider below cannot serve a request. Each request is routed to the provider best placed to serve it at that moment, and the provider handling a request sees its content.',
      '**Our speech-to-text and analysis provider (United States)** – transcribes your voice notes, analyses each full transcript for emotion, screens your messages for safety, and generates the short titles shown in your session list.',
      '**Our embedding provider (United States)** – creates the numerical representations ("embeddings") that let the mentor remember your conversations across weeks. One is created for every chat message.',
    ] },
    { t: 'p', text: 'Switching between providers is automatic and seamless. See "Who else sees your data" for what each category of provider receives and where it processes it; the named list is available on request.' },
    { t: 'h3', text: 'What the AI reads when it writes your weekly report' },
    { t: 'p', text: 'When a week ends, the report is written from every voice note you recorded that week, read in full and word for word, together with your goal, the reason you gave for it, the days you missed, and — from your second week on — the whole of the previous week\'s report. It is done in two passes: the AI first writes the evidence sheet described above, then the report from it. The next week\'s plan is built from that report, and the mentor reads your latest report in full whenever you chat. Nothing from an earlier, already-written report is regenerated.' },
    { t: 'h3', text: 'What the AI reads when it writes your morning email' },
    { t: 'p', text: 'The morning email\'s subject line and its short reading of your note are written by the AI from the whole of the previous evening\'s transcript, your goal and today\'s task. The rest of the email — the headline and the one-line kick under it — is chosen from lines we wrote ourselves, picked by your situation: your streak, the days you have done or missed this week, the day of the week, and the emotion label and score from last night\'s note. No AI provider sees anything for those lines; they are selected on our own server.' },
    { t: 'h3', text: 'How we protect your data with AI providers' },
    { t: 'p', text: 'Each provider\'s API terms state that content sent through their API is not used to train or improve their models. We are in the process of finalising formal data processing agreements with these providers that include the same prohibition in contractual form, and we will update this policy once they are executed. If you have any concerns about this interim arrangement, please contact us at [info@june64.com](mailto:info@june64.com) before using the service.' },
    { t: 'h3', text: 'Safety screening' },
    { t: 'p', text: 'Every message you send is checked for language suggesting you may be at risk (a keyword check on our own server) and for misuse (an AI classifier). If risk language is found, the mentor pauses coaching for that message and shows helpline resources instead. No risk flag or profile is stored, and no one is alerted.' },
    { t: 'h3', text: 'The AI gets things wrong' },
    { t: 'p', text: 'AI-generated plans, reports and advice are not always accurate, complete or reliable; may be confidently wrong or produce inappropriate content; and are never medical, psychological or professional advice. Always use your own judgment before acting on AI-generated content.' },
    { t: 'h3', text: 'No automated decision-making' },
    { t: 'p', text: 'No decision with legal or similarly significant effects is made about you automatically. Plans and reports are suggestions only. Nothing here decides anything about your rights, money, employment or access to services. The Article 22 restrictions on automated decision-making do not apply.' },
  ] },

  { id: 'analytics-and-advertising', h: 'Analytics and advertising', blocks: [
    { t: 'p', text: 'Two measurement tools run on the website. Neither ever receives your goal, your messages, your journal, your name or your email address.' },
    { t: 'h3', text: 'Page analytics (cookieless)' },
    { t: 'p', text: 'Our website hosting provider counts page views and the funnel events listed under "What we collect" (a button pressed, a goal typed, a draft built, an account created, a plan built, a plan locked). It sets no cookie and stores no identifier that lasts beyond the day: visits are distinguished with a hash of your IP address and browser that is discarded daily. We rely on legitimate interests for it, because without it we cannot tell whether the site works at all.' },
    { t: 'h3', text: 'The Meta Pixel (only if you allow it)' },
    { t: 'p', text: 'We advertise Feelivate on Meta\'s platforms (Facebook and Instagram). To know whether those ads bring anyone here, and to show them to people likelier to want Feelivate, the site can load the Meta Pixel, a script provided by Meta Platforms Ireland Limited. It is **not loaded until you choose "Allow" in the cookie bar**, and it is never loaded if you choose "No thanks". When it runs it:' },
    { t: 'ul', items: [
      'sets a cookie named `_fbp` (and reads `_fbc` if you arrived from a Meta ad), which identify your browser to Meta for up to 90 days;',
      'reports to Meta the pages you view and the same funnel events as above — start pressed, goal typed, draft built, account created, plan built, plan locked — together with your IP address and browser information;',
      'may let Meta connect that activity to your Meta account, if you have one. Meta acts as an independent controller for what it then does with the data under its own [Privacy Policy](https://www.facebook.com/privacy/policy/) and, for measurement, as our joint controller under Meta\'s Business Tools terms.',
    ] },
    { t: 'p', text: 'Meta processes this data in the United States under the EU–US Data Privacy Framework and its UK extension. The legal basis is your consent (Art 6(1)(a); PECR regulation 6; ePrivacy Directive Art 5(3)). You can change your answer at any time: the "Change my cookie choice" button at the end of this page reopens the question, and choosing "No thanks" stops the pixel from loading on your next page view. Clearing your browser\'s site data also removes the cookie.' },
    { t: 'p', text: 'We use no other advertising, retargeting or analytics service.' },
  ] },

  { id: 'who-else-sees-your-data', h: 'Who else sees your data', blocks: [
    { t: 'p', text: 'We use a small number of service providers ("processors") to run Feelivate. Each processor acts only on our instructions and may not use your data for its own purposes. They are bound either by a data processing agreement or, where noted above for AI providers, by their published API and data processing terms while formal agreements are finalised. Meta, when you allow the pixel, is not a processor but a controller in its own right, as described under "Analytics and advertising".' },
    { t: 'h3', text: 'Our processors' },
    { t: 'p', text: 'These are the categories of processor we use, what each receives and where it processes your data. We update this whenever a processor changes. The named list of our current processors is available on request – email [info@june64.com](mailto:info@june64.com).' },
    { t: 'table', head: ['Processor', 'What it receives', 'Where'], rows: [
      ['Hosting and database provider', 'Hosts our API and database: all account data listed above, and the temporary guest records from the home-page preview. Also serves the one-tap "Done" page linked from daily emails.', 'Singapore'],
      ['Website hosting provider', 'Hosts the website and app front end; receives visitor IP addresses and request logs; provides the cookieless page analytics described above (page views and funnel events, no content).', 'United States (global edge network)'],
      ['AI model providers', 'Chat messages and context (including your latest weekly report in full), from the home-page preview onwards; every voice-note transcript of a week, in full, when its report is written, with your goal, your reason and the previous week\'s report; plan generation; the subject line and mentor\'s reading in your morning email, written from the previous evening\'s transcript; full transcripts for emotion analysis when the provider below cannot serve the request.', 'United States'],
      ['Speech-to-text and analysis provider', 'Voice audio for speech-to-text (discarded after transcription); each full transcript for emotion analysis; messages for safety screening; first messages for session titles.', 'United States'],
      ['Embedding provider', 'Every chat message, to create the embeddings used for long-term memory.', 'United States'],
      ['Vector-memory provider', 'Long-term memory: the text of each chat exchange with its embedding, keyed to your account.', 'Frankfurt, Germany'],
      ['Email delivery provider', 'Email address, name, today\'s task text, a sentence from your previous evening\'s voice note and your mentor\'s short reading of it, a subject line written from that note, your streak and the week\'s done/missed days, and — on days when a line refers to it — the emotion label or score from that note (for example "Yesterday was a 4/10"); verification codes; evening, recovery, countdown and weekly-review emails (headline, badge, three scores and one of your own lines); the one "your week is waiting" note (the draft\'s theme and a link back to it); contact-form forwards. Task emails carry one-tap links (Done, and a 👍/👎 on whether the task was clear) that are signed to your account and expire within two days, and links that open a specific view of the app.', 'United States company; messages are dispatched from Tokyo, Japan'],
      ['Google LLC – sign-in and Calendar', 'Only if you sign in with Google or connect Google Calendar: identity data; calendar events created from your plan.', 'United States'],
      ['Google LLC – Firebase Cloud Messaging', 'Only if you use the Android app and allow notifications: your phone\'s push token and the short text of each notification (today\'s task, an evening nudge, "your review is in"). Google delivers the message and does not keep its content for its own use.', 'United States'],
    ] },
    { t: 'p', text: 'If you reply to a task email, your reply arrives in our support inbox ([info@june64.com](mailto:info@june64.com)) and is handled like any message you send us.' },
    { t: 'h3', text: 'When we share your data' },
    { t: 'p', text: 'Apart from our processors, and Meta where you have allowed the pixel, we share your personal data with no one, except where we are legally compelled to (e.g. a valid court order or binding legal obligation), or where it is necessary to establish or defend legal claims.' },
    { t: 'h3', text: 'If Feelivate is ever sold or merged' },
    { t: 'p', text: 'If Feelivate is ever sold or merged, your data may transfer to the buyer. We will tell you before that happens, and you will be able to delete your account first.' },
  ] },

  { id: 'international-transfers', h: 'Sending data outside the EU and UK', blocks: [
    { t: 'p', text: 'Feelivate\'s servers and several of our processors are located outside the European Economic Area and the United Kingdom. Your data is processed in Singapore (our API and database), the United States (website hosting and analytics, AI providers, email provider, Google, and Meta if you allow the pixel), Japan (email dispatch) and Germany (long-term memory).' },
    { t: 'h3', text: 'Safeguards for international transfers' },
    { t: 'p', text: 'Transfers outside the EEA and the UK are covered by one of the following safeguards under Chapter V of the GDPR and the UK GDPR:' },
    { t: 'ul', items: [
      'an adequacy decision (Japan holds an EU adequacy decision, and providers certified under the EU–US Data Privacy Framework and its UK extension are covered by one); or',
      'the European Commission\'s Standard Contractual Clauses, with the UK Addendum or International Data Transfer Agreement where UK law applies, together with a transfer impact assessment and supplementary measures where needed.',
    ] },
    { t: 'p', text: 'The safeguard relied on for each provider depends on that provider\'s certification status at the time; you can ask us which applies, and for a copy of the safeguards we rely on, by emailing [info@june64.com](mailto:info@june64.com).' },
  ] },

  { id: 'retention', h: 'How long we keep it', blocks: [
    { t: 'p', text: 'We keep your personal data only for as long as necessary to provide the service or as required by law.' },
    { t: 'table', head: ['Data', 'Retention period'], rows: [
      ['A guest preview you did not turn into an account (goal, answers, draft, IP address)', 'Erased automatically seven days after it was created; sooner on request'],
      ['A guest preview you did turn into an account', 'Becomes part of your account the moment you sign up, and follows the rows below'],
      ['Account, plans, chats, journals, emotion logs, reports and their evidence sheets, long-term memory, the record of which emails and lines you were sent — including everything belonging to a goal you have finished', 'For as long as your account remains open. Finishing a goal stops new plans, reports and task emails for it; it does not delete anything'],
      ['Everything – on account deletion', 'Erased immediately and permanently'],
      ['Consent records', 'For the life of your account, then deleted with it'],
      ['Email verification codes', '10 minutes, then cleared automatically'],
      ['Push-notification token (Android app)', 'Until you turn notifications off in the app, sign out of it, or delete your account'],
      ['Feedback you send us', 'For as long as it is useful for improving the service; deleted with your account, and you can ask us to delete yours sooner at any time'],
      ['Page analytics', 'Held by our website hosting provider as daily counts; the per-visit hash that distinguishes visitors is discarded each day'],
      ['The Meta Pixel\'s cookie', 'Up to 90 days, set by Meta in your browser only after you allow it; removed when you clear your site data'],
      ['Service logs', 'A limited period set by our hosting platforms, then deleted'],
      ['Inactive accounts', 'Not deleted automatically. Your account and data stay until you delete them (Profile → Delete account). If we introduce automatic deletion of inactive accounts, we will update this policy and email you first'],
      ['Records we must keep by law (e.g. tax)', 'For the statutory period'],
    ] },
    { t: 'h3', text: 'Real deletion' },
    { t: 'p', text: 'Deletion is permanent deletion. We do not keep a hidden "deleted" copy of your account. Once deleted, your data cannot be recovered.' },
  ] },

  { id: 'your-rights', h: 'Your rights', blocks: [
    { t: 'p', text: 'Under the GDPR and UK GDPR you have the following rights, free of charge. Two of them work instantly inside the app:' },
    { t: 'table', head: ['Right', 'What it means', 'How to use it'], rows: [
      ['Access (Art 15)', 'Get a copy of everything we hold about you', 'Profile → Download my data – an instant JSON file'],
      ['Portability (Art 20)', 'Take your data elsewhere', 'The same export – machine-readable JSON'],
      ['Erasure (Art 17)', 'Delete everything', 'Profile → Delete account – immediate and permanent. For a guest preview you never signed up for, email us (see "Trying Feelivate without an account")'],
      ['Rectification (Art 16)', 'Correct wrong or incomplete data', 'Edit it in the app, or email us'],
      ['Restriction (Art 18)', 'Freeze processing of your data', 'Email [info@june64.com](mailto:info@june64.com)'],
      ['Objection (Art 21)', 'Object to processing based on legitimate interests — including the "your week is waiting" email and the cookieless visit counting', 'Email [info@june64.com](mailto:info@june64.com)'],
      ['Withdraw consent (Art 7(3))', 'Withdraw any consent you have given', 'Turn off task emails or disconnect Calendar in the app; turn off notifications in the Android app; choose "No thanks" for the Meta Pixel with the button at the end of this page. To withdraw consent for wellbeing-data processing, email us – this stops the journal and emotion features, since we would no longer have a basis to run them'],
    ] },
    { t: 'h3', text: 'How we respond' },
    { t: 'p', text: 'For anything handled by email, we will respond within one month. If a request is complex, we may extend this by up to two further months and will tell you why within the first month.' },
    { t: 'h3', text: 'Identity verification' },
    { t: 'p', text: 'We may ask you to confirm your identity before acting on an emailed request. This is only so that we do not hand your journal to someone else.' },
    { t: 'h3', text: 'Withdrawal of consent' },
    { t: 'p', text: 'Where we rely on your consent, withdrawal is as easy as it was to give. Withdrawal does not make our earlier processing unlawful, but it stops us from processing your data for that purpose going forward.' },
    { t: 'h3', text: 'Complaints' },
    { t: 'p', text: 'If you think we have handled your data wrongly, please tell us first – we would like the chance to fix it. You also have the right to complain directly to a data protection supervisory authority:' },
    { t: 'table', head: ['Region', 'Authority'], rows: [
      ['EU / EEA', 'The authority in the country where you live, work, or where you think the problem happened. A list is published by the [European Data Protection Board](https://edpb.europa.eu/about-edpb/about-edpb/members_en).'],
      ['UK', 'The Information Commissioner\'s Office (ICO) – [ico.org.uk](https://ico.org.uk) or 0303 123 1113.'],
    ] },
  ] },

  { id: 'security', h: 'Security', blocks: [
    { t: 'p', text: 'We take the security of your data seriously and have implemented appropriate technical and organisational measures to protect it.' },
    { t: 'table', head: ['Measure', 'What we do'], rows: [
      ['Password protection', 'Passwords are hashed with Argon2 – we cannot see your password. Passwords must be at least 8 characters'],
      ['Encryption in transit', 'All traffic is encrypted with HTTPS/TLS'],
      ['Encryption at rest', 'Google Calendar refresh tokens are encrypted at rest with a key held separately from the database'],
      ['Access control', 'Access to your data is scoped to your own account and enforced server-side on every request. A guest preview\'s token can reach only that preview, and expires after 24 hours'],
      ['Rate limiting', 'Login, sign-up, guest preview, verification-code, contact-form, feedback, data-export and account-deletion endpoints are rate-limited against brute force and abuse'],
      ['Log redaction', 'Known identifiers (such as email addresses) are redacted from our logs; message and journal content is never logged'],
      ['Consent ledger', 'Every consent decision is recorded as its own dated entry, so we can show what you agreed to and when'],
    ] },
    { t: 'h3', text: 'Our commitment' },
    { t: 'p', text: 'No system is perfectly secure. If a breach occurs, we will notify the relevant supervisory authority within 72 hours of becoming aware of it, where required; and if the breach is likely to result in a high risk to your rights and freedoms, we will notify you directly and without undue delay.' },
  ] },

  { id: 'cookies', h: 'Cookies and local storage', blocks: [
    { t: 'p', text: 'Feelivate itself sets no cookies. The only cookie that can appear is Meta\'s `_fbp`, and only after you allow the Meta Pixel in the cookie bar — see "Analytics and advertising". That is why the bar asks one question and nothing else.' },
    { t: 'h3', text: 'Local storage' },
    { t: 'p', text: 'We store a small amount of data in your browser\'s local storage. All of it is strictly necessary to provide the service you asked for, or records a choice you made, which is why it is exempt from the consent requirement under the ePrivacy Directive and PECR:' },
    { t: 'table', head: ['Key', 'Purpose'], rows: [
      ['feelivate_consent_ads', 'Your answer to the cookie bar ("1" allowed, "0" declined), so you are asked once'],
      ['feelivate_guest', 'During a home-page preview: the temporary guest token, the goal you typed and the draft\'s theme, for 24 hours, so a reload or a trip to the sign-up page does not lose the draft. Removed the moment you create an account or start over'],
      ['feelivate_handoff_<id>', 'Set once when a preview\'s draft arrives in your new account, so the plan can explain its two buttons; removed the first time you press one'],
      ['access_token', 'Keeps you signed in (30-day token)'],
      ['user_id, user_name', 'Shows your name and loads your data'],
      ['active_session_id', 'Remembers which goal you had open'],
      ['feelivate-theme', 'Your light/dark choice, only if you set one manually (otherwise the device setting is followed and nothing is stored)'],
      ['feelivate_onboarding_<id>', 'Whether you have completed the guided tour'],
      ['last_journal_date_…', 'Whether today\'s journal has been recorded (locks the mic for the day)'],
      ['slip_reason_…, recovery_line_…', 'The reason you chose for a missed day and the recovery line shown afterwards'],
      ['feelivate-feedback:<id>, feelivate-feedback-moments:<id>', 'Whether we have already asked you for feedback, and which in-app feedback moments have been asked, so each is asked once'],
    ] },
    { t: 'h3', text: 'Logging out' },
    { t: 'p', text: 'Logging out clears the authentication entries (sign-in token, user id and name, open goal) from your local storage. The remaining functional keys contain no content beyond dates, short labels and your choices, and are cleared when you clear your browser data.' },
    { t: 'h3', text: 'Changing your cookie choice' },
    { t: 'p', text: 'Use the "Change my cookie choice" button at the end of this page. If we ever add any other non-essential cookie or tool, we will ask before loading it and update this section.' },
  ] },

  { id: 'children', h: 'Children', blocks: [
    { t: 'p', text: 'Feelivate is for adults. You must be 18 or over to use it, including the home-page preview.' },
    { t: 'h3', text: 'Age verification' },
    { t: 'p', text: 'We ask you to confirm your age at sign-up. By creating an account, you confirm that you are at least 18 years old.' },
    { t: 'h3', text: 'What we do if we learn otherwise' },
    { t: 'p', text: 'We do not knowingly collect data from anyone under 18. If we learn that an account belongs to someone under 18, we will close the account immediately, delete all associated data, and notify you at the email address provided.' },
    { t: 'h3', text: 'Reporting' },
    { t: 'p', text: 'If you believe a minor has created an account, please email us at [info@june64.com](mailto:info@june64.com) and we will investigate and delete it.' },
  ] },

  { id: 'changes', h: 'Changes to this policy', blocks: [
    { t: 'p', text: 'We may update this Privacy Policy from time to time.' },
    { t: 'h3', text: 'Material changes' },
    { t: 'p', text: 'If we change this policy in a way that materially affects you, we will update the version number and date at the top of this document, and ask you to review and accept the change the next time you sign in. You will have the opportunity to review the changes before continuing to use the service.' },
    { t: 'h3', text: 'No silent changes' },
    { t: 'p', text: 'You will not be silently opted into anything new. Whenever this policy is updated, you will be notified. If you do not accept the updated policy you will not be able to continue using the application; access is restored once you accept the revised policy.' },
    { t: 'h3', text: 'What changed on 21 December 2026' },
    { t: 'ul', items: [
      'The home-page preview (trying the mentor before sign-up) and how its temporary record is handled.',
      'Measurement: cookieless page analytics, and the Meta Pixel loaded only with your consent. The previous version said the site had no analytics or pixels; that was true when it was written and is no longer, and this version says what runs.',
      'The one "your week is waiting" email the morning after a draft is left unlocked.',
      'Push notifications from the Android app.',
      'New local-storage keys, and the guest retention period.',
    ] },
    { t: 'h3', text: 'Previous versions' },
    { t: 'p', text: 'Previous versions of this policy are available on request – email [info@june64.com](mailto:info@june64.com).' },
  ] },

  { id: 'confidentiality', h: 'Confidentiality', blocks: [
    { t: 'p', text: 'You acknowledge that the Service may contain information that is designated confidential by us, and that you shall not disclose such information without our prior written consent. Your information is confidential and will not be divulged to any third party unless we are legally required to do so to the appropriate authorities. We will not sell, share or rent your personal information to any third party, or use your email address for unsolicited mail. Any emails sent by us will only be in connection with the provision of the agreed services, and you may ask us to stop such communications at any time.' },
  ] },

  { id: 'ico-registration', h: 'UK data protection registration', blocks: [
    { t: 'p', text: 'Our registration with the Information Commissioner\'s Office (ICO) is in progress. We will publish the registration number here as soon as it is issued; registrations can be verified at [ico.org.uk/register](https://ico.org.uk/ESDWebPages/Search).' },
  ] },

  { id: 'contact', h: 'Contact', blocks: [
    { t: 'p', text: 'If you have any questions or concerns, or would like to exercise your rights, please contact us.' },
    { t: 'table', head: ['', ''], rows: [
      ['Email', '[info@june64.com](mailto:info@june64.com)'],
      ['Post', 'JUNE64 Limited, 124–128 City Road, London, England'],
    ] },
    { t: 'h3', text: 'EU representative (GDPR Art 27)' },
    { t: 'p', text: 'We are in the process of appointing a representative in the European Union under Article 27 of the GDPR, and will publish their details here once appointed. Until then, please contact us directly at [info@june64.com](mailto:info@june64.com) on any data protection matter – you may write in your own language.' },
  ] },
];

export default function PrivacyPage() {
  const { isMobile } = useWindowSize();
  return (
    <PageShell
      seo={{
        title: 'Privacy Policy | Feelivate',
        description:
          "How Feelivate collects, uses and protects your data — plans, voice notes, emotion logs, the home-page preview, and the one measurement pixel that runs only with your consent. We never sell personal data.",
        path: '/privacy',
      }}
    >
      <PageHero
        kicker="Legal"
        title="Privacy Policy"
        subtitle="How we collect, use, and protect your information."
        isMobile={isMobile}
      />
      <LegalDoc lastUpdated={LAST_UPDATED} version={POLICY_VERSION} sections={SECTIONS} />
      {/* The one cookie choice, reversible from the document that explains it. */}
      <div style={{ maxWidth: '760px', margin: '0 auto', padding: isMobile ? '0 20px 56px' : '0 48px 72px' }}>
        <button
          type="button"
          onClick={() => window.dispatchEvent(new Event(COOKIE_CHOICES_EVENT))}
          style={{
            background: 'transparent', color: 'var(--text-primary)', border: '1px solid var(--border-medium)',
            borderRadius: '100px', padding: '11px 18px', fontSize: '13px', fontWeight: 700, cursor: 'pointer',
            fontFamily: "'Satoshi', 'Inter', system-ui, sans-serif", letterSpacing: '0.02em', minHeight: '44px',
          }}
        >
          Change my cookie choice
        </button>
      </div>
    </PageShell>
  );
}
