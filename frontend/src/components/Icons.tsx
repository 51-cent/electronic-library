import type {CSSProperties} from "react";

const ICONS_MAP = {
    logo: ({className, style}: { className?: string; style?: CSSProperties }) => (
        <svg viewBox="0 0 32 32" width="32" height="32" fill="none" aria-hidden="true" className={className}
             style={style}>
            <path d="M4 6h9a4 4 0 0 1 4 4v17a5 5 0 0 0-4-2H4V6Zm24 0h-7a4 4 0 0 0-4 4v17a5 5 0 0 1 4-2h7V6Z"
                  stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round"/>
        </svg>
    ),
};

export type IconType = keyof typeof ICONS_MAP;

export function Icons({type, className, style}: { type: IconType, className?: string, style?: CSSProperties }) {
    return ICONS_MAP[type]({className: className, style: style});
}