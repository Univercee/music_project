import { Button as KitButton, type ButtonVariant as KitVariant } from '@fml/ui';
import type { ButtonHTMLAttributes } from 'react';

/**
 * The application's button, drawn by the UI kit.
 *
 * The names are the application's own (what the action is to the page), the look is
 * the kit's: primary: the main action; secondary: any other action; ghost: an action
 * inside a line or a list; sound: playing and recording.
 */
type Variant = 'primary' | 'secondary' | 'ghost' | 'sound';
type Size = 'sm' | 'md' | 'lg';

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: Size;
}

const VARIANTS: Record<Variant, KitVariant> = {
  primary: 'primary',
  secondary: 'ghost',
  ghost: 'text',
  sound: 'secondary',
};

export function Button({ variant = 'primary', size = 'md', children, ...props }: ButtonProps) {
  return (
    // The kit sizes a button by the device; `lg` is its usual size.
    <KitButton variant={VARIANTS[variant]} size={size === 'sm' ? 'sm' : 'md'} {...props}>
      {children}
    </KitButton>
  );
}

const LINK_BASE =
  'inline-flex items-center justify-center rounded-full px-5 py-2.5 text-sm font-semibold whitespace-nowrap transition-colors';

const LINK_VARIANTS = {
  primary: 'bg-brand text-on-brand shadow-xs hover:bg-[var(--hs-color-primary-hover)]',
  secondary: 'bg-sunken text-ink hover:bg-line',
} as const;

/**
 * The classes of a link that reads as a button: an action that is a navigation
 * ("Take the test", "New lesson"). It stays a link, so it opens in a new tab.
 */
export const linkButton = (variant: keyof typeof LINK_VARIANTS = 'primary') => `${LINK_BASE} ${LINK_VARIANTS[variant]}`;
