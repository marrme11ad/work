// Class names for each Button variant, kept apart from the component so other elements (links) can use them too.
import { cva, type VariantProps } from 'class-variance-authority'

export const buttonVariants = cva('btn', {
  variants: {
    variant: { default: '', primary: 'primary', danger: 'danger', ghost: 'ghost', link: 'link' },
    size: { default: '', sm: 'small', lg: 'large' },
  },
  defaultVariants: { variant: 'default', size: 'default' },
})

export type ButtonVariantProps = VariantProps<typeof buttonVariants>
