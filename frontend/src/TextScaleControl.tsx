import { useEffect, useState } from "react";

export type TextScale = "normal" | "large" | "xlarge";

const STORAGE_KEY = "endoscopy-os.text-scale";
// 작은 글자가 많아 기본값은 한 단계 크게 둔다.
export const DEFAULT_TEXT_SCALE: TextScale = "large";

const OPTIONS: Array<{ value: TextScale; label: string; title: string }> = [
  { value: "normal", label: "가", title: "글자 보통" },
  { value: "large", label: "가+", title: "글자 크게" },
  { value: "xlarge", label: "가++", title: "글자 아주 크게" },
];

export function parseTextScale(value: string | null): TextScale {
  return value === "normal" || value === "large" || value === "xlarge"
    ? value
    : DEFAULT_TEXT_SCALE;
}

function readStoredScale(): TextScale {
  try {
    return parseTextScale(window.localStorage.getItem(STORAGE_KEY));
  } catch {
    return DEFAULT_TEXT_SCALE;
  }
}

/** 화면 전체 글자 크기. 직원 PC Browser마다 따로 기억하고, 환자정보는 저장하지 않는다. */
export function TextScaleControl() {
  const [scale, setScale] = useState<TextScale>(readStoredScale);

  useEffect(() => {
    document.documentElement.dataset.textScale = scale;
    try {
      window.localStorage.setItem(STORAGE_KEY, scale);
    } catch {
      // 저장이 막힌 Browser에서도 지금 화면에는 적용한다.
    }
  }, [scale]);

  return (
    <div className="text-scale-control" role="radiogroup" aria-label="글자 크기">
      {OPTIONS.map((option) => (
        <button
          type="button"
          role="radio"
          key={option.value}
          aria-checked={scale === option.value}
          title={option.title}
          className={scale === option.value ? "is-selected" : ""}
          onClick={() => setScale(option.value)}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}
