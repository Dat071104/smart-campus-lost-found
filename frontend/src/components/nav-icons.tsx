/** Presentational-only icons for the persistent navigation. */

type IconProps = { className?: string };
const base = "h-5 w-5 shrink-0";

export function IconFeed({ className = base }: IconProps) {
  return <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><path strokeLinecap="round" d="M4 6h16M4 12h16M4 18h10" /></svg>;
}
export function IconCreate({ className = base }: IconProps) {
  return <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><path strokeLinecap="round" d="M12 5v14M5 12h14" /><rect x="3" y="3" width="18" height="18" rx="5" /></svg>;
}
export function IconMyPosts({ className = base }: IconProps) {
  return <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><path strokeLinecap="round" d="M8 7h8M8 12h8M8 17h5" /><rect x="4" y="4" width="16" height="16" rx="3" /></svg>;
}
export function IconChat({ className = base }: IconProps) {
  return <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><path strokeLinecap="round" strokeLinejoin="round" d="M5 18l-1 3 3.5-1.5A8 8 0 1 0 5 18z" /></svg>;
}
export function IconBell({ className = base }: IconProps) {
  return <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><path strokeLinecap="round" strokeLinejoin="round" d="M6 9a6 6 0 1 1 12 0c0 3.5 1.5 5 2 6H4c.5-1 2-2.5 2-6zM10 19a2 2 0 0 0 4 0" /></svg>;
}
export function IconProfile({ className = base }: IconProps) {
  return <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><circle cx="12" cy="9" r="3.5" /><path strokeLinecap="round" d="M5.5 19c1.5-3 4-4.5 6.5-4.5S17 16 18.5 19" /></svg>;
}
export function IconAdmin({ className = base }: IconProps) {
  return <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><path strokeLinecap="round" strokeLinejoin="round" d="M12 3l8 4v5c0 4.5-3.2 7.8-8 9-4.8-1.2-8-4.5-8-9V7l8-4z" /></svg>;
}
