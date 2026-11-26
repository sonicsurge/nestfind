import { CookieConsentBanner } from "./_components/CookieConsentBanner";
import { PublicFooter, PublicHeader } from "./_components/PublicChrome";

export default function PublicLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div className="flex min-h-screen flex-col">
      <PublicHeader />
      <div className="flex-1">{children}</div>
      <PublicFooter />
      <CookieConsentBanner />
    </div>
  );
}
