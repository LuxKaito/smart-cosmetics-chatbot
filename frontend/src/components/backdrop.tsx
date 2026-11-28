import Image from "next/image";

/** Decorative full-page background (fixed, behind the content). */
export function Backdrop({ src }: { src: string }) {
  return (
    <div aria-hidden className="pointer-events-none fixed inset-0 -z-10 bg-background">
      <Image src={src} alt="" fill sizes="100vw" preload className="object-cover opacity-90" />
    </div>
  );
}
