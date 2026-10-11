import { BREAKPOINTS, COLOR_GROUPS, DEVICES, RADII, SHADOWS, SPACING, TYPE_STYLES } from '../tokens';

import { Block, Section } from './Layout';
import styles from './showcase.module.css';
import { useTokenValue } from './useDevice';

function Swatch({ token }: { token: string }) {
  const value = useTokenValue(`--hs-color-${token}`);
  return (
    <li className={styles.swatch}>
      <span className={styles.swatchColor} style={{ background: `var(--hs-color-${token})` }} />
      <span className={styles.swatchInfo}>
        <span className="hs-label">{token}</span>
        <span className={`hs-mono ${styles.muted}`}>{value.toUpperCase()}</span>
      </span>
    </li>
  );
}

export function Foundations() {
  return (
    <Section id="foundations" number="01" title="Основы" note="Токены: на них ссылается всё остальное">
      <Block
        wide
        title="Цвет"
        note="Правило 60-30-10: 60 % нейтральная база, 30 % оливковый лавр, 10 % лавандовый акцент."
        usage="background: var(--hs-color-bg-surface);"
      >
        <div className={styles.ratio} aria-hidden>
          <span style={{ flex: 60, background: 'var(--hs-color-bg-sunken)' }}>60 % · база</span>
          <span style={{ flex: 30, background: 'var(--hs-color-secondary-default)', color: '#fff' }}>30 % · лавр</span>
          <span style={{ flex: 10, background: 'var(--hs-color-primary-default)', color: '#fff' }}>10 %</span>
        </div>
        {COLOR_GROUPS.map((group) => (
          <div key={group.title} className={styles.group}>
            <h4 className={`hs-overline ${styles.muted}`}>{group.title}</h4>
            <ul className={styles.swatches}>
              {group.tokens.map((token) => (
                <Swatch key={token} token={token} />
              ))}
            </ul>
          </div>
        ))}
      </Block>

      <Block
        wide
        title="Типографика"
        note="EB Garamond — заголовки и числа, Manrope — текст и интерфейс, JetBrains Mono — частоты и такты. Размер каждого стиля зависит от устройства."
        usage='<h1 className="hs-display">…</h1>'
      >
        <div className={styles.tableScroll}>
          <table className={styles.typeTable}>
            <thead>
              <tr className={`hs-overline ${styles.muted}`}>
                <th scope="col">Стиль</th>
                {DEVICES.map((device) => (
                  <th key={device} scope="col">
                    {device} · {BREAKPOINTS[device].width}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {TYPE_STYLES.map((style) => (
                <tr key={style.name}>
                  <th scope="row">
                    <span className="hs-label">{style.name}</span>
                    <span className={`hs-mono ${styles.muted}`}>.{style.className}</span>
                    <span className={`hs-mono ${styles.muted}`}>{style.family}</span>
                  </th>
                  {DEVICES.map((device) => (
                    // Pinning the device on the cell is all it takes to see that size.
                    <td key={device} data-device={device}>
                      <span className={style.className}>{style.sample}</span>
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Block>

      <Block title="Отступы" note="Шаг 4 px." usage="gap: var(--hs-spacing-4);">
        <ul className={styles.scale}>
          {SPACING.map((step) => (
            <li key={step}>
              <span className={styles.spacingBox} style={{ width: `var(--hs-spacing-${step})`, height: `var(--hs-spacing-${step})` }} />
              <span className="hs-label">{step * 4}</span>
              <span className={`hs-mono ${styles.muted}`}>spacing-{step}</span>
            </li>
          ))}
        </ul>
      </Block>

      <Block title="Скругления" note="md — формы, lg — карточки, 2xl — ступени лада, full — кнопки и чипы." usage="border-radius: var(--hs-radius-lg);">
        <ul className={styles.scale}>
          {RADII.map((radius) => (
            <li key={radius}>
              <span className={styles.radiusBox} style={{ borderRadius: `var(--hs-radius-${radius})` }} />
              <span className="hs-label">{radius}</span>
              <span className={`hs-mono ${styles.muted}`}>radius-{radius}</span>
            </li>
          ))}
        </ul>
      </Block>

      <Block wide title="Тени и фокус" note="XS — карточки и кнопки, SM — наведение, MD — шапка, XL — тёмные акцентные карточки. Focus — кольцо клавиатурного фокуса." usage="box-shadow: var(--hs-shadow-xs);">
        <ul className={styles.scale}>
          {SHADOWS.map((shadow) => (
            <li key={shadow}>
              <span className={styles.shadowBox} style={{ boxShadow: `var(--hs-${shadow})` }} />
              <span className="hs-label">{shadow}</span>
            </li>
          ))}
        </ul>
      </Block>

      <Block title="Полосы прокрутки" note="Тонкий бегунок без дорожки — у страницы и у всего, что прокручивается внутри неё. Класс hs-scroll-hidden убирает полосу совсем." usage="scrollbar-color: var(--hs-scrollbar-thumb) var(--hs-scrollbar-track);">
        <div className={styles.scrollSample} tabIndex={0} role="region" aria-label="Пример прокрутки">
          {Array.from({ length: 12 }, (_, index) => (
            <p key={index} className="hs-body-s">
              Строка {index + 1}: прокрутите, чтобы увидеть бегунок.
            </p>
          ))}
        </div>
      </Block>

      <Block title="Элементы форм" note="Обычные checkbox, radio, range и select из HTML выглядят одинаково во всех браузерах и при любой системной теме. Для новых экранов есть компоненты Toggle, Select и TextField." usage='<input type="checkbox" />'>
        <div className={styles.formSample}>
          <label>
            <input type="checkbox" defaultChecked /> Отмечен
          </label>
          <label>
            <input type="checkbox" /> Не отмечен
          </label>
          <label>
            <input type="checkbox" disabled /> Недоступен
          </label>
          <label>
            <input type="radio" name="showcase-radio" defaultChecked /> Мажор
          </label>
          <label>
            <input type="radio" name="showcase-radio" /> Минор
          </label>
          <label>
            Громкость <input type="range" defaultValue={70} aria-label="Громкость" />
          </label>
          <select aria-label="Размер такта" defaultValue="4/4">
            <option>2/4</option>
            <option>3/4</option>
            <option>4/4</option>
          </select>
          <select aria-label="Недоступный список" disabled>
            <option>Недоступен</option>
          </select>
        </div>
      </Block>

      <Block wide title="Брейкпоинты и сетка" note="Три опорные ширины. Размеры компонентов переключаются вместе с ними — или принудительно, атрибутом data-device." usage='<div data-device="mobile">…</div>'>
        <ul className={styles.breakpoints}>
          {DEVICES.map((device) => {
            const point = BREAKPOINTS[device];
            return (
              <li key={device}>
                <div className={styles.grid} style={{ padding: `0 ${point.margin / 4}px`, gap: point.gutter / 4, aspectRatio: `${point.width} / 420` }}>
                  {Array.from({ length: point.columns }, (_, index) => (
                    <span key={index} />
                  ))}
                </div>
                <span className="hs-h3">
                  {device} · {point.width} px
                </span>
                <span className={`hs-mono ${styles.muted}`}>
                  {point.range} · {point.columns} колонок · поля {point.margin} · межколонник {point.gutter}
                </span>
              </li>
            );
          })}
        </ul>
      </Block>
    </Section>
  );
}
