import Link from "next/link";

/** Three strokes of floor tape and the name. `short` leaves only the strokes on a phone. */
export function Brand({ short, className = "" }: { short?: boolean; className?: string }) {
  return (
    <Link href="/" className={`flex shrink-0 items-center gap-2 ${className}`}>
      <svg aria-hidden viewBox="0 0 34 18" className="h-[18px] w-[34px]">
        {[0, 11, 22].map((x) => (
          <path key={x} d={`M${x + 6} 0h6l-6 18h-6z`} fill="var(--color-tape)" />
        ))}
      </svg>
      <span className={`font-sign text-[26px] leading-none font-bold ${short ? "max-sm:sr-only" : ""}`}>AFTERSHOW</span>
    </Link>
  );
}
