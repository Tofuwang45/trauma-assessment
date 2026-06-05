/**
 * Static website mockup for the trauma assessment chatbot.
 * No backend — all messages are scripted for stakeholder preview.
 * Supports pt-BR (default) and English.
 */

const BAR_COUNT = 12;
const STORAGE_KEY = "trauma-demo-locale";

const LOCALES = {
  "pt-BR": {
    htmlLang: "pt-BR",
    ui: {
      pageTitle: "Apoio — demonstração web",
      languageLabel: "Idioma",
      orgName: "Canal de Apoio",
      demoBadge: "Demonstração",
      aiDisclosure:
        "Sou um assistente digital, não uma pessoa. Não substituo terapeuta, médico, advogado ou abrigo — ajudo a entender opções e canais de apoio.",
      privacyStrip: "Demonstração — nenhum dado é enviado ou armazenado.",
      scenarioLabel: "Cenário",
      scenarioSelectAria: "Selecionar cenário de demonstração",
      chatAria: "Conversa",
      micAria: "Gravar mensagem de voz",
      textInputAria: "Mensagem de texto",
      placeholderDefault: "Escreva uma mensagem…",
      placeholderFollowUp: "Escreva uma mensagem para continuar…",
      sendBtn: "Enviar",
      sendAria: "Enviar mensagem",
      footerTitle: "Linhas de apoio (Brasil)",
      hotline180: "<strong>180</strong> — Central da Mulher (24h)",
      hotline100: "<strong>100</strong> — Disque Direitos Humanos (24h)",
      hotline190: "<strong>190</strong> — Emergência policial",
      hotline192: "<strong>192</strong> — SAMU",
      playVoice: "Reproduzir mensagem de voz",
      pauseVoice: "Pausar reprodução",
      voiceUser: "Mensagem de voz",
      voiceBot: "Resposta em voz",
      showTranscript: "Ver transcrição",
      hideTranscript: "Ocultar transcrição",
      handoffChip: "Conectando com atendente humano",
      crisisElevated:
        "Situação de risco elevado detectada. Linhas recomendadas: <strong>180</strong> (mulheres) e <strong>100</strong> (geral).",
      crisisAcute:
        "Risco imediato. Ligue <strong>190</strong> (polícia) ou <strong>192</strong> (SAMU) se houver perigo agora.",
      toastMic: "Demonstração: gravação desativada.",
      toastNoMore: "Demonstração: não há mais respostas neste cenário.",
    },
    scenarios: [
      {
        id: "initial",
        label: "Conversa inicial",
        crisisLevel: null,
        messages: [
          {
            role: "user",
            type: "voice",
            duration: "0:14",
            transcript:
              "Oi… eu não sei bem por onde começar. No trabalho me sinto muito insegura, como se não pudesse sair quando quero.",
          },
          {
            role: "bot",
            type: "voice",
            duration: "0:22",
            transcript:
              "Ouço que você está em uma situação muito difícil. Sou um assistente digital — não sou uma pessoa, mas estou aqui para ajudar você a entender opções de apoio. Você não precisa contar detalhes agora. Podemos ir no seu ritmo, ou você pode pausar quando quiser. Você decide o próximo passo.",
          },
        ],
        textFollowUp: null,
      },
      {
        id: "low-confidence",
        label: "Áudio não compreendido",
        crisisLevel: null,
        messages: [
          {
            role: "user",
            type: "voice",
            duration: "0:09",
            transcript: "(áudio com ruído de fundo, difícil de entender)",
          },
          {
            role: "bot",
            type: "text",
            content:
              "Eu não consegui entender bem o áudio. Você pode repetir ou, se preferir, me mandar por texto. Estou aqui.",
          },
        ],
        textFollowUp: {
          botReply: {
            role: "bot",
            type: "text",
            content:
              "Obrigada por escrever. Pelo que você descreveu, parece que a situação no trabalho é pesada e que você sente pouca liberdade para sair. Não vou pedir detalhes agora. Se quiser, podemos falar sobre canais de apoio — ou você pode pausar. Você decide o próximo passo.",
          },
        },
      },
      {
        id: "elevated",
        label: "Situação elevada",
        crisisLevel: "elevated",
        messages: [
          {
            role: "user",
            type: "text",
            content:
              "Eles ficaram com meus documentos. Disseram que eu devo dinheiro e não posso ir embora. Tenho medo.",
          },
          {
            role: "bot",
            type: "text",
            content:
              "Ouço que você está passando por algo muito sério — documentos retidos e medo de sair são sinais importantes. Vou conectar você com alguém da equipe que pode ajudar mais. Enquanto isso, você pode ligar 180 (Central da Mulher, 24h, sigiloso) ou 100 (Disque Direitos Humanos, 24h, sigiloso). Você decide se quer continuar aqui ou ligar agora.",
            handoff: true,
          },
          {
            role: "bot",
            type: "voice",
            duration: "0:28",
            transcript:
              "Repito os números para você ouvir: 180 para mulheres em situação de violência, 100 para denúncias e orientação em geral. Ambos são gratuitos e sigilosos. Estou aqui se quiser continuar conversando. Você decide o próximo passo.",
            handoff: true,
          },
        ],
        textFollowUp: null,
      },
    ],
  },
  en: {
    htmlLang: "en",
    ui: {
      pageTitle: "Support — web demo",
      languageLabel: "Language",
      orgName: "Support Channel",
      demoBadge: "Demo",
      aiDisclosure:
        "I'm a digital assistant, not a person. I don't replace a therapist, doctor, lawyer, or shelter — I help you understand options and support channels.",
      privacyStrip: "Demo — no data is sent or stored.",
      scenarioLabel: "Scenario",
      scenarioSelectAria: "Select demonstration scenario",
      chatAria: "Conversation",
      micAria: "Record voice message",
      textInputAria: "Text message",
      placeholderDefault: "Type a message…",
      placeholderFollowUp: "Type a message to continue…",
      sendBtn: "Send",
      sendAria: "Send message",
      footerTitle: "Support hotlines (Brazil)",
      hotline180: "<strong>180</strong> — Women's Hotline (24h)",
      hotline100: "<strong>100</strong> — Human Rights Hotline (24h)",
      hotline190: "<strong>190</strong> — Police emergency",
      hotline192: "<strong>192</strong> — Ambulance (SAMU)",
      playVoice: "Play voice message",
      pauseVoice: "Pause playback",
      voiceUser: "Voice message",
      voiceBot: "Voice reply",
      showTranscript: "Show transcript",
      hideTranscript: "Hide transcript",
      handoffChip: "Connecting you with a human responder",
      crisisElevated:
        "Elevated risk detected. Recommended lines: <strong>180</strong> (women) and <strong>100</strong> (general).",
      crisisAcute:
        "Immediate risk. Call <strong>190</strong> (police) or <strong>192</strong> (ambulance) if you are in danger now.",
      toastMic: "Demo: recording is disabled.",
      toastNoMore: "Demo: no more replies in this scenario.",
    },
    scenarios: [
      {
        id: "initial",
        label: "Opening conversation",
        crisisLevel: null,
        messages: [
          {
            role: "user",
            type: "voice",
            duration: "0:14",
            transcript:
              "Hi… I'm not sure where to start. At work I feel very unsafe, like I can't leave when I want to.",
          },
          {
            role: "bot",
            type: "voice",
            duration: "0:22",
            transcript:
              "I hear that you're in a very difficult situation. I'm a digital assistant — not a person — but I'm here to help you understand support options. You don't need to share details now. We can go at your pace, or you can pause whenever you want. You decide the next step.",
          },
        ],
        textFollowUp: null,
      },
      {
        id: "low-confidence",
        label: "Audio not understood",
        crisisLevel: null,
        messages: [
          {
            role: "user",
            type: "voice",
            duration: "0:09",
            transcript: "(audio with background noise, hard to understand)",
          },
          {
            role: "bot",
            type: "text",
            content:
              "I didn't understand the audio well. You can repeat it or, if you prefer, send me a text message. I'm here.",
          },
        ],
        textFollowUp: {
          botReply: {
            role: "bot",
            type: "text",
            content:
              "Thank you for writing. From what you described, it sounds like the situation at work is heavy and you feel little freedom to leave. I won't ask for details now. If you'd like, we can talk about support channels — or you can pause. You decide the next step.",
          },
        },
      },
      {
        id: "elevated",
        label: "Elevated situation",
        crisisLevel: "elevated",
        messages: [
          {
            role: "user",
            type: "text",
            content:
              "They kept my documents. They said I owe money and I can't leave. I'm scared.",
          },
          {
            role: "bot",
            type: "text",
            content:
              "I hear you're going through something very serious — retained documents and fear of leaving are important signs. I'll connect you with someone on the team who can help more. In the meantime, you can call 180 (Women's Hotline, 24h, confidential) or 100 (Human Rights Hotline, 24h, confidential). You decide whether to stay here or call now.",
            handoff: true,
          },
          {
            role: "bot",
            type: "voice",
            duration: "0:28",
            transcript:
              "I'll repeat the numbers for you to hear: 180 for women experiencing violence, 100 for reports and general guidance. Both are free and confidential. I'm here if you want to keep talking. You decide the next step.",
            handoff: true,
          },
        ],
        textFollowUp: null,
      },
    ],
  },
};

/** @type {HTMLElement} */
const chatEl = document.getElementById("chat");
/** @type {HTMLSelectElement} */
const scenarioSelect = document.getElementById("scenario-select");
/** @type {HTMLElement} */
const crisisBanner = document.getElementById("crisis-banner");
/** @type {HTMLElement} */
const toastEl = document.getElementById("toast");
/** @type {HTMLFormElement} */
const inputForm = document.getElementById("input-form");
/** @type {HTMLInputElement} */
const textInput = document.getElementById("text-input");
/** @type {HTMLButtonElement} */
const micBtn = document.getElementById("mic-btn");
/** @type {NodeListOf<HTMLButtonElement>} */
const langButtons = document.querySelectorAll(".lang-btn");

let currentLocale = "pt-BR";
let activeScenarioId = "initial";
let textFollowUpUsed = false;
let toastTimeout = null;

function ui() {
  return LOCALES[currentLocale].ui;
}

function getScenarios() {
  return LOCALES[currentLocale].scenarios;
}

function getScenario(id) {
  return getScenarios().find((s) => s.id === id) ?? getScenarios()[0];
}

function applyStaticTranslations() {
  const strings = ui();
  document.documentElement.lang = LOCALES[currentLocale].htmlLang;
  document.title = strings.pageTitle;

  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const key = el.getAttribute("data-i18n");
    if (strings[key] !== undefined) {
      if (strings[key].includes("<strong>")) {
        el.innerHTML = strings[key];
      } else {
        el.textContent = strings[key];
      }
    }
  });

  document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
    const key = el.getAttribute("data-i18n-placeholder");
    if (strings[key] !== undefined) {
      el.placeholder = strings[key];
    }
  });

  document.querySelectorAll("[data-i18n-aria]").forEach((el) => {
    const key = el.getAttribute("data-i18n-aria");
    if (strings[key] !== undefined) {
      el.setAttribute("aria-label", strings[key]);
    }
  });

  const langGroup = document.getElementById("lang-switch");
  if (langGroup && strings.languageLabel) {
    langGroup.setAttribute("aria-label", strings.languageLabel);
  }

  const micTitle = strings.micAria;
  if (micTitle) {
    micBtn.title = micTitle;
  }
}

function updateLangButtons() {
  langButtons.forEach((btn) => {
    const active = btn.dataset.lang === currentLocale;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-pressed", String(active));
  });
}

function rebuildScenarioSelect() {
  const prev = activeScenarioId;
  scenarioSelect.innerHTML = "";
  for (const s of getScenarios()) {
    const opt = document.createElement("option");
    opt.value = s.id;
    opt.textContent = s.label;
    scenarioSelect.appendChild(opt);
  }
  const exists = getScenarios().some((s) => s.id === prev);
  activeScenarioId = exists ? prev : getScenarios()[0].id;
  scenarioSelect.value = activeScenarioId;
}

function updateInputPlaceholder() {
  const scenario = getScenario(activeScenarioId);
  const strings = ui();
  textInput.placeholder =
    scenario.textFollowUp && !textFollowUpUsed
      ? strings.placeholderFollowUp
      : strings.placeholderDefault;
}

function showToast(messageKey, durationMs = 2800) {
  const message = ui()[messageKey] ?? messageKey;
  toastEl.textContent = message;
  toastEl.classList.remove("hidden");
  toastEl.classList.add("visible");
  if (toastTimeout) clearTimeout(toastTimeout);
  toastTimeout = setTimeout(() => {
    toastEl.classList.remove("visible");
    toastEl.classList.add("hidden");
  }, durationMs);
}

function buildWaveformBars() {
  const wrap = document.createElement("div");
  wrap.className = "waveform";
  wrap.setAttribute("aria-hidden", "true");
  for (let i = 0; i < BAR_COUNT; i++) {
    const bar = document.createElement("span");
    bar.className = "bar";
    bar.style.height = `${6 + (i % 5) * 3}px`;
    wrap.appendChild(bar);
  }
  return wrap;
}

function createVoiceBubble(msg) {
  const strings = ui();
  const bubble = document.createElement("div");
  bubble.className = "bubble voice-bubble";

  const playBtn = document.createElement("button");
  playBtn.type = "button";
  playBtn.className = "play-btn";
  playBtn.setAttribute("aria-label", strings.playVoice);
  const playIcon = document.createElement("span");
  playIcon.className = "icon-play";
  playIcon.setAttribute("aria-hidden", "true");
  playBtn.appendChild(playIcon);

  const waveform = buildWaveformBars();
  const duration = document.createElement("span");
  duration.className = "voice-duration";
  duration.textContent = msg.duration ?? "0:00";

  playBtn.addEventListener("click", () => {
    const playing = playBtn.classList.toggle("playing");
    waveform.classList.toggle("playing", playing);
    playBtn.setAttribute("aria-label", playing ? strings.pauseVoice : strings.playVoice);
    if (playing) {
      setTimeout(() => {
        playBtn.classList.remove("playing");
        waveform.classList.remove("playing");
        playBtn.setAttribute("aria-label", strings.playVoice);
      }, 4000);
    }
  });

  bubble.append(playBtn, waveform, duration);
  return bubble;
}

function createMessageRow(msg) {
  const strings = ui();
  const row = document.createElement("div");
  row.className = `msg-row ${msg.role}`;

  if (msg.type === "voice") {
    row.appendChild(createVoiceBubble(msg));

    const label = document.createElement("span");
    label.className = "voice-label";
    const labelText = msg.role === "user" ? strings.voiceUser : strings.voiceBot;
    label.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="${
      msg.role === "user"
        ? "M12 14a3 3 0 0 0 3-3V6a3 3 0 1 0-6 0v5a3 3 0 0 0 3 3z"
        : "M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3z"
    }"/></svg> ${labelText}`;
    row.appendChild(label);

    if (msg.transcript && msg.role === "bot") {
      const wrap = document.createElement("div");
      wrap.className = "transcript-wrap";

      const toggle = document.createElement("button");
      toggle.type = "button";
      toggle.className = "transcript-toggle";
      toggle.textContent = strings.showTranscript;

      const transcript = document.createElement("p");
      transcript.className = "transcript-text";
      transcript.textContent = msg.transcript;

      toggle.addEventListener("click", () => {
        const visible = transcript.classList.toggle("visible");
        toggle.textContent = visible ? strings.hideTranscript : strings.showTranscript;
        toggle.setAttribute("aria-expanded", String(visible));
      });
      toggle.setAttribute("aria-expanded", "false");

      wrap.append(toggle, transcript);
      row.appendChild(wrap);
    }
  } else {
    const bubble = document.createElement("div");
    bubble.className = "bubble";
    const p = document.createElement("p");
    p.className = "bubble-text";
    p.textContent = msg.content;
    bubble.appendChild(p);
    row.appendChild(bubble);
  }

  if (msg.handoff) {
    const chip = document.createElement("span");
    chip.className = "handoff-chip";
    chip.textContent = strings.handoffChip;
    row.appendChild(chip);
  }

  return row;
}

function updateCrisisBanner(scenario) {
  const strings = ui();
  if (scenario.crisisLevel === "elevated") {
    crisisBanner.classList.remove("hidden");
    crisisBanner.innerHTML = strings.crisisElevated;
  } else if (scenario.crisisLevel === "acute") {
    crisisBanner.classList.remove("hidden");
    crisisBanner.innerHTML = strings.crisisAcute;
  } else {
    crisisBanner.classList.add("hidden");
    crisisBanner.textContent = "";
  }
}

function renderChat(scenario) {
  chatEl.innerHTML = "";
  textFollowUpUsed = false;
  for (const msg of scenario.messages) {
    chatEl.appendChild(createMessageRow(msg));
  }
  updateCrisisBanner(scenario);
  updateInputPlaceholder();
  textInput.disabled = false;
  textInput.value = "";
  chatEl.scrollTop = chatEl.scrollHeight;
}

function appendMessage(msg) {
  chatEl.appendChild(createMessageRow(msg));
  chatEl.scrollTop = chatEl.scrollHeight;
}

function handleScenarioChange() {
  activeScenarioId = scenarioSelect.value;
  renderChat(getScenario(activeScenarioId));
}

function handleTextSubmit(event) {
  event.preventDefault();
  const text = textInput.value.trim();
  if (!text) return;

  const scenario = getScenario(activeScenarioId);

  appendMessage({ role: "user", type: "text", content: text });
  textInput.value = "";

  if (scenario.textFollowUp && !textFollowUpUsed) {
    textFollowUpUsed = true;
    textInput.disabled = true;
    updateInputPlaceholder();
    setTimeout(() => {
      appendMessage(scenario.textFollowUp.botReply);
    }, 800);
    return;
  }

  showToast("toastNoMore");
}

function setLocale(locale) {
  if (!LOCALES[locale] || locale === currentLocale) return;
  currentLocale = locale;
  try {
    localStorage.setItem(STORAGE_KEY, locale);
  } catch {
    /* ignore */
  }
  applyStaticTranslations();
  updateLangButtons();
  rebuildScenarioSelect();
  renderChat(getScenario(activeScenarioId));
}

function initLocale() {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved && LOCALES[saved]) currentLocale = saved;
  } catch {
    /* ignore */
  }
  langButtons.forEach((btn) => {
    btn.addEventListener("click", () => setLocale(btn.dataset.lang));
  });
  updateLangButtons();
}

scenarioSelect.addEventListener("change", handleScenarioChange);
micBtn.addEventListener("click", () => showToast("toastMic"));
inputForm.addEventListener("submit", handleTextSubmit);

initLocale();
applyStaticTranslations();
rebuildScenarioSelect();
renderChat(getScenario(activeScenarioId));
