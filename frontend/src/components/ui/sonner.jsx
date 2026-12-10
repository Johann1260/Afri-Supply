import { Toaster as Sonner, toast } from "sonner"
import { CheckCircle, WarningCircle, Warning, Info, CircleNotch } from "@phosphor-icons/react"

// Notifications aux couleurs d'AfriSupply : carte blanche, liseré et icône de couleur selon le type.
const Toaster = (props) => (
  <Sonner
    theme="light"
    position="top-right"
    closeButton
    gap={10}
    offset={16}
    duration={4500}
    className="toaster group"
    icons={{
      success: <CheckCircle className="w-5 h-5 text-emerald-600" weight="fill" />,
      error: <WarningCircle className="w-5 h-5 text-red-600" weight="fill" />,
      warning: <Warning className="w-5 h-5 text-amber-500" weight="fill" />,
      info: <Info className="w-5 h-5 text-primary" weight="fill" />,
      loading: <CircleNotch className="w-5 h-5 text-accent animate-spin" weight="bold" />,
    }}
    toastOptions={{
      unstyled: false,
      classNames: {
        toast:
          "group toast !rounded-xl !border !border-slate-200 !border-l-4 !bg-white !text-slate-800 !shadow-[0_10px_30px_-10px_rgba(3,65,104,0.35)] !font-sans !py-3.5 !pl-4 !pr-5 !gap-3",
        title: "!font-semibold !text-[0.9rem] !leading-snug",
        description: "!text-slate-500 !text-[0.8rem]",
        success: "!border-l-emerald-500",
        error: "!border-l-red-500",
        warning: "!border-l-amber-400",
        info: "!border-l-primary",
        loading: "!border-l-accent",
        default: "!border-l-accent",
        actionButton: "!bg-accent !text-white !rounded-lg !font-semibold",
        cancelButton: "!bg-slate-100 !text-slate-600 !rounded-lg",
        closeButton: "!bg-white !border-slate-200 !text-slate-400 hover:!text-slate-700",
      },
    }}
    {...props} />
)

export { Toaster, toast }
