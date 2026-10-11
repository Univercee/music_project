import { Icon, ICON_NAMES } from '../components/Icon';

import { Block, Section } from './Layout';
import styles from './showcase.module.css';

export function Icons() {
  return (
    <Section id="icons" number="02" title="Иконки" note={`${ICON_NAMES.length} глифов на сетке 24 × 24, цвет — текущий цвет текста`}>
      <Block wide title="Icon" note="Без label иконка — украшение и скрыта от экранного диктора; с label — изображение с именем." usage='<Icon name="mic" size={20} />'>
        <ul className={styles.icons}>
          {ICON_NAMES.map((name) => (
            <li key={name}>
              <Icon name={name} size={24} />
              <span className={`hs-caption ${styles.muted}`}>{name}</span>
            </li>
          ))}
        </ul>
      </Block>
    </Section>
  );
}
