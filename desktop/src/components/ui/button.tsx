import { cva, type VariantProps } from 'class-variance-authority'
import type { ButtonHTMLAttributes } from 'react'
import { cn } from '../../lib/utils'

const buttonVariants = cva(
  'inline-flex items-center justify-center gap-2 rounded-md border-2 border-[#1d3557] px-4 py-2 text-sm font-medium transition disabled:pointer-events-none disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#1d3557]',
  {
    variants: {
      variant: {
        default: 'bg-[#ffb703] text-[#1d3557] shadow-[3px_3px_0_#1d3557] hover:translate-x-[1px] hover:translate-y-[1px] hover:shadow-[2px_2px_0_#1d3557]',
        stamp: 'bg-[#d62828] text-white shadow-[3px_3px_0_#1d3557] hover:translate-x-[1px] hover:translate-y-[1px] hover:shadow-[2px_2px_0_#1d3557]',
        ghost: 'border-transparent bg-transparent text-[#1d3557] shadow-none hover:bg-[#1d3557]/10',
        outline: 'bg-[#f1faee] text-[#1d3557] hover:bg-white',
      },
    },
    defaultVariants: {
      variant: 'default',
    },
  },
)

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & VariantProps<typeof buttonVariants>

export function Button({ className, variant, ...props }: ButtonProps) {
  return <button className={cn(buttonVariants({ variant }), className)} {...props} />
}
