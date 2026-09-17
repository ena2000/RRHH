import { RolApp } from "@/components/rol-app"

export default function Home() {
  return (
    <div className="flex flex-1 flex-col">
      <RolApp />
      <footer className="mt-auto border-t bg-card/70 px-4 py-4 text-center text-xs text-muted-foreground">
        Los archivos se procesan en tu navegador. Nada se envía a un servidor.
      </footer>
    </div>
  )
}
