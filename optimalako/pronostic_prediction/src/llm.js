import { config } from './config.js';

// Couche d'abstraction LLM : aujourd'hui Gemini (REST direct, zéro dépendance),
// demain Ollama local ou autre — seul ce fichier change.

const GEMINI_BASE = 'https://generativelanguage.googleapis.com/v1beta/models';

export async function ask({ prompt, system, useSearch = false, json = false }) {
  if (!config.geminiKey) {
    throw new Error('GEMINI_API_KEY manquant dans .env (clé gratuite : https://aistudio.google.com/apikey)');
  }
  const model = useSearch ? config.geminiSearchModel : config.geminiModel;
  const body = {
    contents: [{ role: 'user', parts: [{ text: prompt }] }],
    ...(system && { systemInstruction: { parts: [{ text: system }] } }),
    // Le grounding Google Search et le mode JSON strict sont incompatibles :
    // les analystes utilisent la recherche (texte), le synthétiseur le JSON.
    ...(useSearch && { tools: [{ google_search: {} }] }),
    generationConfig: {
      temperature: 0.3,
      ...(json && { responseMimeType: 'application/json' }),
    },
  };

  let res;
  for (let attempt = 1; ; attempt++) {
    res = await fetch(`${GEMINI_BASE}/${model}:generateContent`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'x-goog-api-key': config.geminiKey },
      body: JSON.stringify(body),
    });
    if ((res.status === 429 || res.status === 503) && attempt < 4) {
      const pause = attempt * 20;
      console.warn(`Gemini ${res.status} (${model}), nouvel essai dans ${pause}s…`);
      await new Promise((r) => setTimeout(r, pause * 1000));
      continue;
    }
    break;
  }
  if (!res.ok) throw new Error(`Gemini ${res.status} : ${await res.text()}`);

  const data = await res.json();
  const text = (data.candidates?.[0]?.content?.parts ?? [])
    .map((p) => p.text ?? '')
    .join('');
  if (!text) throw new Error(`Réponse Gemini vide : ${JSON.stringify(data).slice(0, 400)}`);
  return text;
}

export function parseJson(text) {
  // Tolère un éventuel bloc ```json ... ``` autour de la réponse
  const cleaned = text.replace(/^```(?:json)?\s*/i, '').replace(/\s*```\s*$/, '');
  return JSON.parse(cleaned);
}
