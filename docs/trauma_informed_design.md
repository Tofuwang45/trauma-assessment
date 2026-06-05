# Trauma-informed design

This document explains **why** the bot behaves the way it does. It is the
companion to `src/trauma_assessment/worker/prompts.py` (the actual prompt)
and `src/trauma_assessment/worker/handoff.py` (the escalation logic).

It is not a substitute for clinical review. Before any real-user
deployment, a Brazilian clinical psychologist with experience in
gender-based violence and tráfico de pessoas must review:

- the system prompt verbatim,
- the redaction outputs on real or synthetic transcripts,
- the crisis escalation criteria,
- the wording of the "low-confidence" fallback,
- the wording of the spoken hotline append (Ligue 180 / Disque 100 / 190
  / 192).

## Reference frameworks

The implementation draws from:

- SAMHSA's six principles of Trauma-Informed Care (safety; trustworthiness
  and transparency; peer support; collaboration and mutuality; empowerment,
  voice and choice; cultural, historical, gender issues).
- UNODC's *Anti-Human Trafficking Manual for Criminal Justice
  Practitioners* and the *Toolkit to Combat Trafficking in Persons*.
- IRC and Polaris Project published guidance for digital intake.
- Recent literature on "AI empathy gap" warning against deceptive
  anthropomorphism.

## Six principles, mapped to code

| TIC principle             | How it shows up in the system                                                                                              |
| ------------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| Safety                    | Bot is never a single point of failure: every escalated turn also surfaces 190/192 hotlines in the spoken reply; STT low-confidence triggers a "I didn't understand, please repeat" path instead of a guessed answer. |
| Trustworthiness, transparency | The system prompt explicitly forbids deceptive anthropomorphism. If asked, the bot says "Sou um assistente digital, não uma pessoa." Identity is repeated in onboarding (out of scope of MVP — the partner org sets the first-contact template). |
| Peer support / collaboration | The bot always offers a path to a human via `handoff` events. The bot is positioned as a routing tool, not a solo intervener. |
| Empowerment, voice, choice | The bot always ends with a choice ("você decide o próximo passo"). It offers switching channels (voice <-> text). It never tells the user what to do. |
| Cultural / gender issues   | pt-BR throughout. Voice: `pt-BR-Chirp3-HD-Achernar` (warm female voice, Paulista accent). Resource routing splits between Ligue 180 (women) and Disque 100 (all). |
| Resilience-based language  | Validation precedes resource ("Ouço que você está em uma situação muito difícil") — never "tudo vai ficar bem". |

## The "AI empathy gap"

Modern LLMs are extremely good at *appearing* empathetic. That is not the
same as *being* empathetic and can be actively harmful when:

- the user is in acute distress and over-validation delays a needed
  referral to 190 ("você é tão forte" instead of "ligue 190 agora"),
- the user starts to use the bot as a confidant in place of human help,
- the user attributes intentions to the bot that don't exist.

The prompt addresses this with three rules:

1. **Brevity over warmth.** 2-5 short sentences. No emoji. No "eu sei
   como você se sente."
2. **Validate-then-route.** Every reply that detects distress has the
   shape *acknowledgement → orientation → choice*.
3. **No anthropomorphic claims.** No "estou pensando em você",
   "sinto muito" beyond a single acknowledgement, "te entendo
   profundamente".

## Crisis classification

Implemented as a Gemini structured-output field (`crisis_level`), validated
by `worker/llm._parse_reply`. The prompt defines:

- **`none`** — informational, exploratory, or third-party inquiries
  without urgency. Default.
- **`elevated`** — sign(s) of ongoing exploitation / trafficking: documents
  retained, coercive debt, restriction of movement, exploitation, sustained
  abuse. Triggers `needs_handoff=true` and adds 180/100 to the spoken
  reply.
- **`acute`** — imminent violence, current confinement, suicidal ideation,
  child at direct risk, serious injury. Triggers `needs_handoff=true` and
  adds 190/192 to the spoken reply.

The augmentation in `handoff.augment_reply_text` is a **structural
guarantee**: even if Gemini omits the hotline from the spoken text, the
worker appends it. This converts a soft prompt rule into a hard invariant.

## Low-confidence fallback

When `stt.is_low_confidence(transcript)` is true (empty transcript or
confidence below 0.6), the worker:

1. Skips Gemini entirely (it would hallucinate based on noise).
2. Sends `llm.low_confidence_reply()`, a hard-coded safe message: "Eu não
   consegui entender bem o áudio. Você pode repetir ou, se preferir, me
   mandar por texto."
3. Marks the turn with `crisis_level=none` and `needs_handoff=false`.
4. Still applies redaction and persistence (so we know an unintelligible
   turn happened).

This is the most important trauma-informed behaviour in the whole system:
**a system that does not know what was said must not guess**, especially
when the user is in distress.

## Limits of the bot — always communicated

The prompt explicitly forbids:

- diagnostic statements (medical or mental health),
- specific legal advice ("you have a right to X"),
- financial advice,
- opinions about named third parties,
- promises ("you'll be safe", "this will end well"),
- requests for CPF, RG, full address, banking data.

The bot is positioned as **a router to verified human services**, not as a
substitute for them. This is repeated in every escalated reply via the
hotline augmentation, and in the system prompt's "Limites rígidos" section.

## What we still need from human reviewers before going live

The following are open items intentionally left for clinical sign-off and
not closed in the MVP:

1. Validation of the system prompt by at least one Brazilian clinical
   psychologist working with violence-against-women or
   tráfico-de-pessoas survivors.
2. Validation of the hotline numbers in `rag_corpus/*.md` against the
   current Ministério dos Direitos Humanos publications (numbers change).
3. Cultural / regional review of `pt-BR-Chirp3-HD-Achernar` voice
   acceptability across Brazilian regions (Nordeste, Norte, Sul). If
   rejected, swap to a different Chirp3-HD voice in `TTS_VOICE_NAME`.
4. A real, staffed handoff queue consumer subscribed to the `human-handoff`
   Pub/Sub topic. The MVP only emits events; an operator UI is out of
   scope.
5. An onboarding template / first-contact message that establishes
   identity ("Olá, sou um assistente digital...") and consent posture
   before the user sends any sensitive content.
