'use client';

// This quickstart always uses gemini-4-live-translate (EAP host, early access).
// The server fixes the model; the browser only picks the target language.
export const TRANSLATE_MODEL = 'gemini-4-live-translate';

// Vendor allow-list for translate_to. Regional codes such as es-ES, en-US,
// ja-JP, de-DE, ko-KR, es-MX, and spa are rejected mid-stream with an opaque 1007.
export const TRANSLATE_LANGUAGES = [
  { code: 'es', label: 'Spanish (es)' },
  { code: 'fr', label: 'French (fr)' },
  { code: 'ja', label: 'Japanese (ja)' },
  { code: 'pt', label: 'Portuguese (pt)' },
  { code: 'zh', label: 'Chinese (zh)' },
  { code: 'ko', label: 'Korean (ko)' },
  { code: 'hi', label: 'Hindi (hi)' },
  { code: 'ar', label: 'Arabic (ar)' },
  { code: 'de', label: 'German (de)' },
  { code: 'pt-BR', label: 'Portuguese, Brazil (pt-BR)' },
  { code: 'pt-PT', label: 'Portuguese, Portugal (pt-PT)' },
  { code: 'zh-CN', label: 'Chinese, Simplified (zh-CN)' },
  { code: 'zh-Hans', label: 'Chinese, Hans (zh-Hans)' },
  { code: 'cmn', label: 'Mandarin (cmn)' },
] as const;
export type TranslateLanguage = (typeof TRANSLATE_LANGUAGES)[number]['code'];
export const DEFAULT_TRANSLATE_TO: TranslateLanguage = 'es';

export function TranslateOptions({
  translateTo, onTranslateToChange, echoTargetLanguage, onEchoTargetLanguageChange, disabled = false,
}: {
  translateTo: TranslateLanguage;
  onTranslateToChange: (language: TranslateLanguage) => void;
  echoTargetLanguage: boolean;
  onEchoTargetLanguageChange: (echo: boolean) => void;
  disabled?: boolean;
}) {
  return <div className="mt-6 w-full space-y-4 text-left">
    <div>
      <label htmlFor="translate-to" className="text-sm font-medium text-white">Translate to</label>
      <select id="translate-to" value={translateTo} disabled={disabled}
        onChange={event => onTranslateToChange(event.target.value as TranslateLanguage)}
        className="mt-2 w-full rounded-lg border border-[#444] bg-[#101010] px-3 py-2 text-sm text-white disabled:opacity-60">
        {TRANSLATE_LANGUAGES.map(({ code, label }) => <option key={code} value={code}>{label}</option>)}
      </select>
    </div>
    <label htmlFor="echo-target-language" className="flex items-center justify-between text-sm font-medium text-white">
      <span>Echo speech already in the target language</span>
      <input id="echo-target-language" type="checkbox" checked={echoTargetLanguage} disabled={disabled}
        onChange={event => onEchoTargetLanguageChange(event.target.checked)} className="h-4 w-4 accent-primary" />
    </label>
  </div>;
}
