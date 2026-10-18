import { useState } from 'react';

import { Alert } from '../components/Alert';
import { BottomTabBar } from '../components/BottomTabBar';
import { Button, type ButtonVariant } from '../components/Button';
import { Card } from '../components/Card';
import { Checkbox, Radio } from '../components/Checkbox';
import { Chip } from '../components/Chip';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { DataTable } from '../components/DataTable';
import { Footer } from '../components/Footer';
import type { IconName } from '../components/Icon';
import { IconButton, type IconButtonVariant } from '../components/IconButton';
import { LessonCard } from '../components/LessonCard';
import { Meter, Progress } from '../components/Progress';
import { ResonatorCard } from '../components/ResonatorCard';
import { ScaleDegree } from '../components/ScaleDegree';
import { SearchField } from '../components/SearchField';
import { SegmentedControl } from '../components/SegmentedControl';
import { Select } from '../components/Select';
import { SideNav } from '../components/SideNav';
import { Slider } from '../components/Slider';
import { Spinner } from '../components/Spinner';
import { TextArea } from '../components/TextArea';
import { TextField } from '../components/TextField';
import { ToolTile } from '../components/ToolTile';
import { TopBar } from '../components/TopBar';
import { Toggle } from '../components/Toggle';
import { Tuner } from '../components/Tuner';

import { DEGREES, LINKS, MODES, PEOPLE, SIDE_ITEMS, TABS, type Mode } from './data';
import { Block, Sample, Section } from './Layout';
import styles from './showcase.module.css';

const BUTTONS: { variant: ButtonVariant; icon: IconName; label: string; pressed: string }[] = [
  { variant: 'primary', icon: 'play-circle', label: 'Начать диктант', pressed: 'Играет' },
  { variant: 'secondary', icon: 'mic', label: 'Спеть в ладу', pressed: 'Слушаю тон…' },
  { variant: 'ghost', icon: 'score', label: 'Партитура нот', pressed: 'Выбрано' },
];
const LANGUAGES = [
  { value: 'en', label: 'English', lang: 'en' },
  { value: 'ru', label: 'Русский', lang: 'ru' },
  { value: 'zh', label: '中文', lang: 'zh' },
];
const ICON_BUTTONS: { variant: IconButtonVariant; icon: IconName; label: string }[] = [
  { variant: 'primary', icon: 'play', label: 'Воспроизвести' },
  { variant: 'secondary', icon: 'note', label: 'Камертон' },
  { variant: 'tonal', icon: 'volume', label: 'Громкость' },
  { variant: 'neutral', icon: 'repeat', label: 'Повтор' },
  { variant: 'ghost', icon: 'share', label: 'Поделиться' },
];

/** Every component, in every state a learner can meet it in. All of it is live. */
export function Components() {
  const [query, setQuery] = useState('G-dur соль мажор');
  const [archived, setArchived] = useState(false);
  const [open, setOpen] = useState(false);
  const [asking, setAsking] = useState(false);
  const [answered, setAnswered] = useState('ещё не спрашивали');
  const [reference, setReference] = useState(true);
  const [double, setDouble] = useState(false);
  const [mode, setMode] = useState<Mode>('melody');
  const [tonic, setTonic] = useState('I');
  const [cents, setCents] = useState(1.8);
  const [volume, setVolume] = useState(60);
  const [pitch, setPitch] = useState('440 Hz');
  const [section, setSection] = useState('overview');
  const [voice, setVoice] = useState(0);
  const [language, setLanguage] = useState('ru');

  return (
    <Section id="components" number="03" title="Компоненты" note="Все живые: наведите, нажмите, пройдите клавишей Tab">
      <Block wide title="Button" note="primary — одно главное действие на экране, secondary — пение и звук, ghost — всё остальное. Высота 36 / 40 / 44 px по устройству." usage={'<Button variant="primary" icon="play-circle">Начать диктант</Button>'}>
        {BUTTONS.map((button) => (
          <Sample key={button.variant} label={button.variant}>
            <Button variant={button.variant} icon={button.icon}>
              {button.label}
            </Button>
            <Button variant={button.variant} icon={button.icon} pressed>
              {button.pressed}
            </Button>
            <Button variant={button.variant} icon={button.icon} disabled>
              Недоступно
            </Button>
            <Button variant={button.variant}>Без иконки</Button>
          </Sample>
        ))}
        <Sample label="text · sm">
          <Button variant="text">Отправить ещё раз</Button>
          <Button variant="ghost" size="sm">
            Изменить
          </Button>
          <Button size="sm">Сохранить</Button>
        </Sample>
      </Block>

      <Block title="IconButton" note="Круглая кнопка с одной иконкой. label обязателен: это её единственное имя." usage={'<IconButton icon="play" label="Воспроизвести" variant="primary" />'}>
        <Sample label="варианты">
          {ICON_BUTTONS.map((button) => (
            <IconButton key={button.variant} {...button} />
          ))}
        </Sample>
        <Sample label="нажата · недоступна">
          <IconButton icon="repeat" label="Повтор включён" pressed />
          <IconButton icon="mic-off" label="Микрофон выключен" disabled />
        </Sample>
      </Block>

      <Block title="Chip" note="Статус или метка. Смысл несёт текст, цвет его только поддерживает." usage={'<Chip tone="success" icon="check-circle">Освоено 100%</Chip>'}>
        <Sample label="тона">
          <Chip tone="success" icon="check-circle">
            Освоено 100%
          </Chip>
          <Chip tone="focus" icon="focus">
            Текущий фокус
          </Chip>
          <Chip tone="locked" icon="lock">
            Заблокировано
          </Chip>
          <Chip tone="accent">528 Hz Sol</Chip>
          <Chip tone="neutral">Дорийский лад</Chip>
          <Chip tone="danger" icon="blocked">
            Заблокирован
          </Chip>
          <Chip tone="warning">На проверке</Chip>
        </Sample>
      </Block>

      <Block title="SearchField" note="Поле поиска; с onVoice появляется микрофон. Кольцо фокуса — на всём поле." usage={'<SearchField label="Поиск по гаммам" onVoice={listen} />'}>
        <Sample label="с голосовым вводом">
          <SearchField label="Поиск по гаммам" placeholder="Поиск гаммы или лада" value={query} onChange={(event) => setQuery(event.target.value)} onVoice={() => setVoice(voice + 1)} voiceLabel="Голосовой ввод" className={styles.field} />
        </Sample>
        <Sample label="пустое · недоступное">
          <SearchField label="Поиск интервала" placeholder="Поиск гаммы или лада" className={styles.field} />
          <SearchField label="Поиск недоступен" placeholder="Поиск недоступен" disabled className={styles.field} />
        </Sample>
        <p className={`hs-body-s ${styles.muted}`} role="status">
          Запрос: «{query}» · микрофон нажат {voice} раз
        </p>
      </Block>

      <Block title="TextField" note="Одна строка текста с подписью. Подсказка под полем привязана к нему для диктора." usage={'<TextField label="Пароль" type="password" hint="Не короче 10 знаков." />'}>
        <div className={styles.stack}>
          <TextField label="Электронная почта" type="email" placeholder="name@example.com" />
          <TextField label="Пароль" type="password" hint="Не короче 10 знаков." />
          <TextField label="Код приглашения" defaultValue="K7Q2-MX" disabled />
        </div>
      </Block>

      <Block title="Alert" note="Сообщение о состоянии: что произошло, что не удалось, о чём помнить. С live читается диктором сразу." usage={'<Alert tone="danger">Не удалось загрузить данные.</Alert>'}>
        <div className={styles.stack}>
          <Alert title="Проверьте почту">Мы отправили письмо со ссылкой для подтверждения.</Alert>
          <Alert tone="success">Урок пройден. Лучший результат: 100%.</Alert>
          <Alert tone="danger">Не удалось загрузить данные.</Alert>
          <Alert tone="warning" title="Нет соединения">
            Ответы будут отправлены, когда сеть вернётся.
          </Alert>
        </div>
      </Block>

      <Block title="Spinner" note="Ожидание. Слова говорят, чего ждём; кольцо лишь показывает, что страница жива." usage={'<Spinner label="Загрузка…" />'}>
        <Spinner label="Загрузка…" />
      </Block>

      <Block title="Select" note="Один выбор из короткого списка. Список — свой, не системный; стрелки, Enter и Escape работают как в обычном select." usage={'<Select label="Язык" options={languages} value={language} onChange={setLanguage} />'}>
        <Sample label="md · sm с иконкой">
          <Select label="Язык" value={language} onChange={setLanguage} options={LANGUAGES} />
          <Select label="Язык интерфейса" size="sm" icon="globe" value={language} onChange={setLanguage} options={LANGUAGES} />
        </Sample>
        <Sample label="недоступен">
          <Select label="Язык недоступен" value="en" onChange={() => undefined} options={LANGUAGES} disabled />
        </Sample>
      </Block>

      <Block title="Toggle" note="Настройка, которая применяется сразу. Подпись — часть компонента и его доступное имя." usage={'<Toggle label="Гармонический дубль" checked={on} onChange={setOn} />'}>
        <div className={styles.stack}>
          <Toggle label="Аудио-ориентир камертона" description="Непрерывный тон A4" checked={reference} onChange={setReference} />
          <Toggle label="Гармонический дубль" description="Добавлять терцию" checked={double} onChange={setDouble} />
          <Toggle label="Запись сессии" description="Недоступно без микрофона" checked={false} onChange={() => undefined} disabled />
        </div>
      </Block>

      <Block title="SegmentedControl" note="Один выбор из нескольких. Для диктора это группа радиокнопок; стрелки меняют выбор." usage={'<SegmentedControl label="Режим" options={modes} value={mode} onChange={setMode} />'}>
        <SegmentedControl label="Режим упражнения" options={MODES} value={mode} onChange={setMode} />
        <p className={`hs-body-s ${styles.muted}`} role="status">
          Выбрано: {MODES.find((option) => option.value === mode)?.label}
        </p>
      </Block>

      <Block title="ScaleDegree" note="Ступень лада: обычная, выбранная (tonic) и пропетая чисто (sung)." usage={'<ScaleDegree degree="V" syllable="Sol" state="sung" />'}>
        <div className={styles.degrees}>
          {DEGREES.map(([degree, syllable]) => (
            <ScaleDegree key={degree} degree={degree} syllable={syllable} state={degree === tonic ? 'tonic' : degree === 'V' ? 'sung' : 'default'} onClick={() => setTonic(degree)} />
          ))}
        </div>
      </Block>

      <Block title="Progress · Meter" note="Progress — одна полоса; Meter — полоса с названием и числом. Число написано всегда." usage={'<Meter label="Интервалы вверх" value={94} />'}>
        <div className={styles.stack}>
          <Meter label="Интервалы вверх" value={94} />
          <Meter label="Трезвучия в ладу" value={88} tone="lavender" />
          <Meter label="Септаккорды на слух" value={76} tone="soft" />
          <Progress label="Загрузка урока" value={35} />
        </div>
      </Block>

      <Block wide title="TopBar" note="Шапка приложения. На Desktop — вся навигация и эталон строя, на Tablet — первые четыре раздела, на Mobile — заголовок текущего раздела." usage={'<TopBar brand="Harmonic Solfeggio" links={links} activeId={id} onNavigate={go} />'}>
        <div className={styles.frame}>
          <TopBar brand="Harmonic Solfeggio" links={LINKS} activeId={section} onNavigate={setSection} navLabel="Основная" badge={<Chip tone="success">v3.0 Laurel</Chip>} pitch="A4 = 440 Hz" onMenu={() => undefined} menuLabel="Настройки" accountLabel="Профиль" />
        </div>
      </Block>

      <Block title="BottomTabBar" note="Навигация телефона: 3–5 разделов, цель касания 48 px." usage={'<BottomTabBar items={tabs} activeId={id} onSelect={go} />'}>
        <div className={`${styles.frame} ${styles.phone}`}>
          <BottomTabBar label="Разделы" items={TABS} activeId={section} onSelect={setSection} />
        </div>
      </Block>

      <Block title="Checkbox · Radio" note="Выбор с подписью: нажимается вся строка, пояснение читается вместе с подписью. Сам флажок — системный, оформленный стилями кита." usage={'<Checkbox label="В архив" hint="…" checked={on} onChange={…} />'}>
        <div className={styles.stack}>
          <Checkbox label="В архив" hint="Снять с показа для всех, кроме вас." checked={archived} onChange={(event) => setArchived(event.target.checked)} />
          <Radio name="showcase-visibility" label="Приватный" hint="Только вы и ваши ученики." checked={!open} onChange={() => setOpen(false)} />
          <Radio name="showcase-visibility" label="Общедоступный" hint="Показан в хабе и открыт всем." checked={open} onChange={() => setOpen(true)} />
        </div>
      </Block>

      <Block title="TextArea" note="Несколько строк текста с подписью и подсказкой: причина, заметка, комментарий." usage={'<TextArea label="Причина" rows={3} value={text} onChange={…} />'}>
        <TextArea label="Причина" hint="Её увидит модератор." placeholder="Что нужно проверить" />
      </Block>

      <Block title="Slider" note="Значение на шкале: громкость, темп. Название и значение над ползунком; дорожка закрашена до бегунка, стрелки меняют значение по шагу." usage={'<Slider label="Громкость" value={volume} step={5} format={(v) => `${v} %`} onChange={setVolume} />'}>
        <Slider label="Громкость" value={volume} step={5} format={(value) => `${value} %`} onChange={setVolume} />
      </Block>

      <Block title="ConfirmDialog" note="Вопрос перед действием, о котором можно пожалеть. Забирает клавиатуру, Escape и нажатие мимо означают «нет», фокус возвращается на кнопку." usage={'<ConfirmDialog open={asking} title="Убрать ученика?" confirmLabel="Убрать" cancelLabel="Отмена" onConfirm={…} onCancel={…} />'}>
        <div className={styles.stack}>
          <Button variant="ghost" onClick={() => setAsking(true)}>
            Убрать ученика
          </Button>
          <span className="hs-label">Ответ: {answered}</span>
          <ConfirmDialog
            open={asking}
            title="Убрать Анну из учеников?"
            confirmLabel="Убрать"
            cancelLabel="Отмена"
            onConfirm={() => {
              setAnswered('да');
              setAsking(false);
            }}
            onCancel={() => {
              setAnswered('нет');
              setAsking(false);
            }}
          >
            Она потеряет доступ ко всему, чем вы с ней поделились.
          </ConfirmDialog>
        </div>
      </Block>

      <Block title="SideNav" note="Боковая навигация рабочих интерфейсов (администратор, root): Desktop и Tablet. На телефоне её заменяет BottomTabBar." usage={'<SideNav items={items} activeId={id} onSelect={go} heading="Администратор" />'}>
        <div className={`${styles.frame} ${styles.side}`}>
          <SideNav label="Панель" heading="Администратор" items={SIDE_ITEMS} activeId={section === 'scales' ? 'scales' : 'overview'} onSelect={setSection} />
        </div>
      </Block>

      <Block wide title="Footer" note="Низ каждой страницы приложения: логотип со ссылкой на главную, страницы вне разделов и место для своего действия. На узком экране строка переносится." usage={'<Footer brand="EasyMusic" brandHref="/" links={links} actions={report} note="© 2026 EasyMusic" />'}>
        <Footer
          brand="EasyMusic"
          brandHref="#top"
          brandLabel="EasyMusic — главная страница"
          navLabel="Подвал"
          links={[
            { id: 'home', label: 'Главная страница', href: '#top' },
            { id: 'help', label: 'Справка', href: '#help' },
          ]}
          actions={
            <Button variant="secondary" size="sm" icon="help">
              Сообщить об ошибке
            </Button>
          }
          note="© 2026 EasyMusic"
        />
      </Block>

      <Block wide title="DataTable" note="Записи в строках, поля в столбцах. Шире своего места — прокручивается внутри рамки; под строкой можно показать подробности." usage={'<DataTable caption="Учётные записи" columns={columns} rows={rows} rowKey={(row) => row.id} />'}>
        <DataTable
          caption="Учётные записи"
          rows={PEOPLE}
          rowKey={(row) => row.email}
          detail={(row) => (row.note ? <span className={styles.muted}>{row.note}</span> : null)}
          columns={[
            { id: 'name', header: 'Учётная запись', primary: true, cell: (row) => row.name },
            { id: 'email', header: 'Почта', cell: (row) => row.email },
            { id: 'role', header: 'Роль', cell: (row) => <Chip tone={row.role === 'Администратор' ? 'warning' : 'locked'}>{row.role}</Chip> },
            { id: 'lessons', header: 'Уроков', align: 'end', width: '8rem', cell: (row) => row.lessons },
          ]}
        />
      </Block>

      <Block title="Card" note="Поверхность: белая, утопленная и тёмная акцентная." usage={'<Card tone="sunken">…</Card>'}>
        <div className={styles.stack}>
          <Card radius="md">
            <span className="hs-label">surface</span>
          </Card>
          <Card tone="sunken" radius="md">
            <span className="hs-label">sunken</span>
          </Card>
          <Card tone="inverse" radius="md">
            <span className="hs-label">inverse</span>
          </Card>
        </div>
      </Block>

      <Block title="LessonCard" note="Урок в списке: метка, заголовок, прогресс и вход." usage={'<LessonCard tag="Урок 14" title="…" progress={82} actionLabel="Продолжить" />'}>
        <LessonCard tag="Урок 14" duration="12 мин" title="Квинтовый круг и разрешение неустойчивых ступеней" description="Интонационная работа над вводными тонами VII и II в мажорных трезвучиях." progress={82} progressLabel="Прогресс ступени" actionLabel="Продолжить" />
      </Block>

      <Block title="ResonatorCard" note="Тёмная акцентная карточка. Не больше одной на экран." usage={'<ResonatorCard tag="Резонатор" title="…" actionLabel="Подать резонанс" />'}>
        <ResonatorCard tag="Резонатор" title="Чистый тон Solfeggio 528 Hz" description="Частота трансформации и гармонизации слухового нерва в покое." parameter={{ label: 'Синусоида 1.0', value: '-12 dB' }} actionLabel="Подать резонанс" />
      </Block>

      <Block wide title="ToolTile" note="Быстрый инструмент. С onOpen вся плитка — кнопка." usage={'<ToolTile icon="metronome" title="Метроном" value="120 BPM" meta="4/4" />'}>
        <div className={styles.tiles}>
          <ToolTile icon="metronome" title="Метроном" value="120 BPM" meta="4/4" tone="lavender" onOpen={() => undefined} />
          <ToolTile icon="tuning-fork" title="Камертон" value="440.00 Hz" meta="A4" tone="olive" onOpen={() => undefined} />
          <ToolTile icon="shuffle" title="Генератор" value="Ч.4 • М.6" meta="Случайный" tone="neutral" />
          <ToolTile icon="dictation" title="Диктант" value="8 тактов" meta="Экзамен" tone="solid" />
        </div>
      </Block>

      <Block wide title="Tuner" note="Отклонение пропетой ноты от эталона в центах. Передвиньте ползунок — стрелка и число следуют за ним." usage={'<Tuner title="Тюнер" note="G4 Sol • 392.2 Hz" cents={1.8} deviationLabel="Отклонение:" />'}>
        <Tuner
          title="Интонационный тюнер"
          note="G4 Sol • 392.2 Hz"
          cents={cents}
          deviationLabel="Отклонение:"
          status={Math.abs(cents) <= 5 ? 'Чистый унисон' : cents > 0 ? 'Завышено' : 'Занижено'}
          references={['432 Hz', '440 Hz', '444 Hz']}
          activeReference={pitch}
          onReferenceChange={setPitch}
          referencesLabel="Эталон строя"
          calibration="Калибровка активна"
        />
        <label className={`hs-label ${styles.slider}`}>
          Отклонение для примера, центы
          <input type="range" min={-60} max={60} step={0.1} value={cents} onChange={(event) => setCents(Number(event.target.value))} />
        </label>
      </Block>
    </Section>
  );
}
