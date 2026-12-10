import { cn } from '@/lib/utils';
import { Slot } from '@rn-primitives/slot';
import { cva, type VariantProps } from 'class-variance-authority';
import * as React from 'react';
import { Platform, Text as RNText } from 'react-native';

const textVariants = cva(
  cn(
    'text-foreground text-base font-sans',
    Platform.select({
      web: 'select-text',
    })
  ),
  {
    variants: {
      // The text roles of the app. Each sets size and face only: headings still say so with
      // `role="heading"` where they are used, since the same look is a button elsewhere.
      variant: {
        default: '',
        /** A screen's name, and the counter's name on Acasă. */
        title: 'font-display-bold text-4xl',
        /** A card's name: "Putere activă", "Evoluție", a sheet's title. */
        cardTitle: 'font-display text-xl',
        /** An item's name in a list of options: a module, a preset. */
        itemTitle: 'font-display text-base',
        /** A section's name on its engraved plate (see SectionHeading). */
        plate: 'font-display text-base uppercase leading-5 tracking-widest text-plate-foreground',
        /** Notes and secondary lines. */
        muted: 'text-sm text-muted-foreground',
      },
    },
    defaultVariants: {
      variant: 'default',
    },
  }
);

type TextVariantProps = VariantProps<typeof textVariants>;

const TextClassContext = React.createContext<string | undefined>(undefined);

function Text({
  className,
  asChild = false,
  variant = 'default',
  ...props
}: React.ComponentProps<typeof RNText> &
  React.RefAttributes<typeof RNText> &
  TextVariantProps & {
    asChild?: boolean;
  }) {
  const textClass = React.useContext(TextClassContext);
  const Component = asChild ? Slot : RNText;
  return <Component className={cn(textVariants({ variant }), textClass, className)} {...props} />;
}

export { Text, TextClassContext };
