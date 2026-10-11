import type { Meta, StoryObj } from '@storybook/react-vite';
import { useState } from 'react';
import { fn } from 'storybook/test';

import { ScaleDegree } from './ScaleDegree';

const DEGREES = [
  ['I', 'Do'],
  ['II', 'Re'],
  ['III', 'Mi'],
  ['IV', 'Fa'],
  ['V', 'Sol'],
  ['VI', 'La'],
  ['VII', 'Si'],
] as const;

function Scale() {
  const [tonic, setTonic] = useState('I');
  return (
    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
      {DEGREES.map(([degree, syllable]) => (
        <ScaleDegree key={degree} degree={degree} syllable={syllable} state={degree === tonic ? 'tonic' : degree === 'V' ? 'sung' : 'default'} onClick={() => setTonic(degree)} />
      ))}
    </div>
  );
}

const meta = {
  title: 'Components/ScaleDegree',
  component: ScaleDegree,
  args: { degree: 'II', syllable: 'Re', state: 'default', onClick: fn() },
  argTypes: { state: { control: 'inline-radio', options: ['default', 'tonic', 'sung'] } },
} satisfies Meta<typeof ScaleDegree>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {};

/** The degree chosen now. */
export const Tonic: Story = { args: { degree: 'I', syllable: 'Do', state: 'tonic' } };

/** Taken in tune. */
export const Sung: Story = { args: { degree: 'V', syllable: 'Sol', state: 'sung' } };

/** A row of them is a scale: press a degree to choose it. */
export const Row: Story = { render: () => <Scale /> };
