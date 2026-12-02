import type { ThemeConfig } from 'antd'

export function createAntdTheme(rootStyles: CSSStyleDeclaration): ThemeConfig {
    const value = (name: string) => rootStyles.getPropertyValue(name).trim()
    const number = (name: string) => Number.parseFloat(value(name))

    // AntD строит производные цвета в JavaScript, поэтому получает значения,
    // прочитанные из :root, а не строки вида var(--accent).
    return {
        token: {
            colorPrimary: value('--accent'),
            colorTextBase: value('--main-color'),
            colorText: value('--main-color'),
            colorTextHeading: value('--main-color'),
            colorTextSecondary: value('--color-text-secondary'),
            colorTextDescription: value('--color-text-secondary'),
            colorTextPlaceholder: value('--color-text-secondary'),
            colorBgLayout: value('--color-background'),
            colorBgContainer: value('--color-surface'),
            colorBorderSecondary: value('--color-border'),
            colorBorder: value('--color-border'),
            colorSuccess: value('--color-success'),
            colorWarning: value('--color-warning'),
            colorError: value('--color-error'),
            fontFamily: value('--font-body'),
            fontSize: number('--font-size-body'),
            borderRadius: number('--radius-md'),
            borderRadiusLG: number('--radius-lg'),
            controlHeight: number('--control-height'),
            motion: number('--motion-enabled') === 1,
        },
        components: {
            Layout: {
                bodyBg: value('--color-background'),
                headerBg: value('--color-background'),
                footerBg: value('--color-background'),
                headerColor: value('--main-color'),
                headerHeight: 'auto',
                headerPadding: 0,
                footerPadding: 0,
            },
        },
    }
}
