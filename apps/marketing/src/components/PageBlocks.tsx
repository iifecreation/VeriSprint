import type { ReactNode } from "react";
import Image from "next/image";
import Link from "next/link";
import type { ProductFeature } from "@/lib/products";
import { cardAccent } from "@/lib/palette";
import { KineticHeading } from "@/components/KineticText";
import { HeroBackground } from "@/components/HeroBackground";
import { Reveal, FadeInOnLoad } from "@/components/Reveal";
import { GsapCascadeGrid, GsapParallaxFrame, GsapScrambleBadge } from "@/components/GsapMotion";
import { MagicCard } from "@/components/magicui/magic-card";
import { ShimmerButton } from "@/components/magicui/shimmer-button";
import { FAQSection, KineticArrow, Section, SecondaryButton } from "@/components/ui";

export type HeroCta = { label: string; href: string };

export type HeroStatCard = {
  eyebrow: string;
  value: string;
  note: string;
};

export type HeroMedia = {
  src: string;
  alt: string;
  caption?: string;
};

/**
 * Reusable asymmetric two-column Swiss editorial hero matching the homepage
 * aesthetic across every internal route (`HeroBackground` architectural rails,
 * tight-tracked `KineticHeading` left column, optional right stat/CTA lockup).
 */
export function EditorialPageHero({
  eyebrow,
  title,
  accentText,
  subtitle,
  stat,
  media,
  primaryCta,
  secondaryCta,
  rightSlot,
}: {
  eyebrow?: string;
  title: string;
  accentText?: string;
  subtitle?: string;
  stat?: HeroStatCard;
  media?: HeroMedia;
  primaryCta?: HeroCta;
  secondaryCta?: HeroCta;
  rightSlot?: ReactNode;
}) {
  const hasRightRail = Boolean(stat || media || primaryCta || secondaryCta || rightSlot);

  return (
    <Section
      variant="default"
      className="border-b border-[var(--line)] bg-[var(--background)]"
      innerClassName="pt-10 pb-14 sm:pt-14 sm:pb-18"
      background={<HeroBackground />}
    >
      <div className={hasRightRail ? "grid gap-10 lg:grid-cols-12 lg:items-center" : "mx-auto max-w-4xl"}>
        <div className={hasRightRail ? "lg:col-span-7" : ""}>
          {eyebrow && (
            <FadeInOnLoad delay={0.02}>
              <p className="mb-5 inline-flex items-center gap-2 rounded-full border border-[var(--line-strong)] bg-white px-3.5 py-1 font-mono text-[11px] font-semibold uppercase tracking-wider text-[#014251] shadow-xs">
                <span className="h-1.5 w-1.5 rounded-full bg-[#0d9488]" aria-hidden />
                <GsapScrambleBadge text={eyebrow} />
              </p>
            </FadeInOnLoad>
          )}
          <KineticHeading
            as="h1"
            immediate
            delay={0.05}
            text={title}
            accentText={accentText}
            className="text-4xl font-medium tracking-[-0.04em] text-[#111111] sm:text-5xl lg:text-[64px] !leading-[1.03]"
          />
          {subtitle && (
            <FadeInOnLoad delay={0.14}>
              <p className="mt-5 max-w-2xl text-base sm:text-lg leading-relaxed text-[var(--text-muted)]">{subtitle}</p>
            </FadeInOnLoad>
          )}
          {(primaryCta || secondaryCta) && media && (
            <FadeInOnLoad delay={0.2}>
              <div className="mt-8 flex flex-wrap items-center gap-3">
                {primaryCta && (
                  <Link href={primaryCta.href} className="group">
                    <ShimmerButton className="px-7 py-3.5 text-sm sm:text-base">
                      <span>{primaryCta.label}</span>
                      <KineticArrow className="h-4 w-4" />
                    </ShimmerButton>
                  </Link>
                )}
                {secondaryCta && (
                  <SecondaryButton href={secondaryCta.href} className="px-6 py-3.5 text-sm sm:text-base">
                    {secondaryCta.label}
                  </SecondaryButton>
                )}
              </div>
            </FadeInOnLoad>
          )}
        </div>

        {hasRightRail && (
          <div className="lg:col-span-5">
            {rightSlot ?? (
              <FadeInOnLoad delay={0.18}>
                <div className="studio-card overflow-hidden rounded-3xl">
                  {media && (
                    <div className="relative overflow-hidden border-b border-[var(--line)] bg-[#fafafc]">
                      <GsapParallaxFrame scrubShift={4}>
                        <Image
                          src={media.src}
                          alt={media.alt}
                          width={800}
                          height={560}
                          unoptimized
                          priority
                          className="h-56 w-full object-cover sm:h-64"
                        />
                      </GsapParallaxFrame>
                      {media.caption && (
                        <span className="absolute bottom-3 left-3 z-10 rounded-full border border-[#e7e9f0] bg-white/90 px-3 py-1 font-mono text-[10px] font-semibold uppercase tracking-wider text-[#014251] backdrop-blur-xs">
                          <GsapScrambleBadge text={media.caption} />
                        </span>
                      )}
                    </div>
                  )}

                  {(stat || (!media && (primaryCta || secondaryCta))) && (
                    <div className="space-y-5 p-6">
                      {stat && (
                        <div className={!media && (primaryCta || secondaryCta) ? "border-b border-[var(--line)] pb-4" : ""}>
                          <span className="block font-mono text-[11px] font-semibold uppercase tracking-wider text-[var(--text-dim)]">
                            {stat.eyebrow}
                          </span>
                          <p className="mt-1.5 font-mono text-3xl sm:text-4xl font-bold text-[#111111]">{stat.value}</p>
                          <p className="mt-1.5 text-sm leading-snug text-[var(--text-muted)]">{stat.note}</p>
                        </div>
                      )}

                      {!media && (primaryCta || secondaryCta) && (
                        <div className="flex flex-col gap-2.5 sm:flex-row">
                          {primaryCta && (
                            <Link href={primaryCta.href} className="group flex-1">
                              <ShimmerButton className="w-full py-3 text-sm">
                                <span>{primaryCta.label}</span>
                                <KineticArrow className="h-4 w-4" />
                              </ShimmerButton>
                            </Link>
                          )}
                          {secondaryCta && (
                            <SecondaryButton href={secondaryCta.href} className="px-5 py-3 text-sm">
                              {secondaryCta.label}
                            </SecondaryButton>
                          )}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              </FadeInOnLoad>
            )}
          </div>
        )}
      </div>
    </Section>
  );
}

/**
 * Consistent editorial section header with crisp uppercase monospaced eyebrow
 * and tight-tracked display title.
 */
export function SectionHeader({
  eyebrow,
  title,
  accentText,
  subtitle,
  align = "center",
}: {
  eyebrow?: string;
  title: string;
  accentText?: string;
  subtitle?: string;
  align?: "center" | "left";
}) {
  return (
    <Reveal className={align === "center" ? "mx-auto max-w-3xl text-center mb-14" : "max-w-3xl mb-12"}>
      {eyebrow && (
        <p className="mb-3 font-mono text-xs font-semibold uppercase tracking-widest text-[#0f766e]">{eyebrow}</p>
      )}
      <KineticHeading
        text={title}
        accentText={accentText}
        className="text-3xl font-semibold tracking-[-0.03em] text-[#111111] sm:text-5xl !leading-[1.08]"
      />
      {subtitle && (
        <p className="mt-4 text-base sm:text-lg leading-relaxed text-[var(--text-muted)]">{subtitle}</p>
      )}
    </Reveal>
  );
}

/**
 * Reusable pointer-spotlight studio card grid driven by structured product/feature metadata.
 */
export function FeatureGridSection({
  eyebrow = "Full Feature Lineup",
  title,
  accentText,
  subtitle,
  features,
  variant = "sky",
  columns = 3,
}: {
  eyebrow?: string;
  title: string;
  accentText?: string;
  subtitle?: string;
  features: readonly ProductFeature[];
  variant?: "default" | "sky";
  columns?: 2 | 3;
}) {
  const gridCols = columns === 2 ? "sm:grid-cols-2" : "sm:grid-cols-2 lg:grid-cols-3";

  return (
    <Section variant={variant} className="border-b border-[var(--line)]">
      <SectionHeader eyebrow={eyebrow} title={title} accentText={accentText} subtitle={subtitle} />
      <GsapCascadeGrid className={`mx-auto max-w-6xl grid gap-6 ${gridCols}`}>
        {features.map((item, i) => {
          const accent = cardAccent(i);
          const Icon = item.icon;
          return (
            <MagicCard key={item.title} className="h-full">
              <div className="flex h-full flex-col">
                <div className={`mb-4 flex h-10 w-10 items-center justify-center rounded-xl ${accent.bg} ${accent.text}`}>
                  <Icon className="h-5 w-5" strokeWidth={2} />
                </div>
                <h3 className="text-lg font-semibold text-[#111111] mb-2">{item.title}</h3>
                <p className="text-sm leading-relaxed text-[var(--text-muted)] flex-1">{item.body}</p>
              </div>
            </MagicCard>
          );
        })}
      </GsapCascadeGrid>
    </Section>
  );
}

/**
 * Reusable FAQ section band wrapping our animated accordion list.
 */
export function FAQBand({
  eyebrow = "Common Questions",
  title,
  items,
  variant = "default",
}: {
  eyebrow?: string;
  title: string;
  items: { question: string; answer: ReactNode }[];
  variant?: "default" | "sky";
}) {
  return (
    <Section variant={variant} className="border-b border-[var(--line)]">
      <SectionHeader eyebrow={eyebrow} title={title} />
      <Reveal>
        <FAQSection items={items} />
      </Reveal>
    </Section>
  );
}

/**
 * Editorial asymmetric split visual band featuring studio photography or
 * architectural vector artwork paired with structured narrative points.
 */
export function VisualShowcaseBand({
  eyebrow,
  title,
  accentText,
  subtitle,
  media,
  highlights,
  cta,
  variant = "default",
  reverse = false,
}: {
  eyebrow: string;
  title: string;
  accentText?: string;
  subtitle: string;
  media: HeroMedia;
  highlights?: readonly string[];
  cta?: HeroCta;
  variant?: "default" | "sky";
  reverse?: boolean;
}) {
  return (
    <Section variant={variant} className="border-b border-[var(--line)]">
      <div className="mx-auto grid max-w-6xl items-center gap-10 lg:grid-cols-12">
        <Reveal className={`lg:col-span-6 ${reverse ? "lg:order-2" : ""}`}>
          <p className="mb-3 font-mono text-xs font-semibold uppercase tracking-widest text-[#0f766e]">
            {eyebrow}
          </p>
          <KineticHeading
            text={title}
            accentText={accentText}
            className="text-3xl font-semibold tracking-[-0.03em] text-[#111111] sm:text-4xl !leading-[1.08]"
          />
          <p className="mt-4 text-base leading-relaxed text-[var(--text-muted)]">{subtitle}</p>
          {highlights && highlights.length > 0 && (
            <ul className="mt-6 grid gap-2.5 sm:grid-cols-2">
              {highlights.map((item) => (
                <li
                  key={item}
                  className="flex items-center gap-2 rounded-xl border border-[var(--line)] bg-white px-3.5 py-2.5 text-xs font-semibold text-[#111111]"
                >
                  <span className="h-1.5 w-1.5 rounded-full bg-[#0d9488]" aria-hidden />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          )}
          {cta && (
            <div className="mt-7">
              <Link href={cta.href} className="group inline-flex items-center gap-2 text-sm font-bold text-[#014251] hover:underline">
                <span>{cta.label}</span>
                <KineticArrow className="h-4 w-4" />
              </Link>
            </div>
          )}
        </Reveal>

        <Reveal delay={0.1} className={`lg:col-span-6 ${reverse ? "lg:order-1" : ""}`}>
          <div className="studio-card overflow-hidden rounded-3xl bg-[#fafafc]">
            <GsapParallaxFrame scrubShift={6}>
              <Image
                src={media.src}
                alt={media.alt}
                width={800}
                height={560}
                unoptimized
                className="h-72 w-full object-cover sm:h-80"
              />
            </GsapParallaxFrame>
            {media.caption && (
              <div className="border-t border-[var(--line)] bg-white px-5 py-3 font-mono text-[11px] font-semibold uppercase tracking-wider text-[var(--text-dim)]">
                <GsapScrambleBadge text={media.caption} />
              </div>
            )}
          </div>
        </Reveal>
      </div>
    </Section>
  );
}

/**
 * Saturated mineral-teal architectural closing banner matching the homepage
 * directly above the rounded dark studio footer.
 */
export function ClosingCTABanner({
  title,
  accentText,
  subtitle,
  primaryCta,
  secondaryCta,
}: {
  title: string;
  accentText?: string;
  subtitle: string;
  primaryCta: HeroCta;
  secondaryCta?: HeroCta;
}) {
  return (
    <section className="px-4 py-14 sm:px-6 lg:px-8">
      <Reveal className="mx-auto max-w-6xl rounded-[36px] sm:rounded-[48px] bg-[#014251] px-6 py-16 sm:px-14 text-center text-white shadow-[0_28px_70px_-20px_rgba(1,66,81,0.35)]">
        <KineticHeading
          text={title}
          accentText={accentText}
          accentClassName="text-[#7ce0eb]"
          className="text-3xl font-semibold tracking-[-0.03em] text-white sm:text-5xl mb-5 leading-tight"
        />
        <p className="text-base sm:text-lg text-white/80 mb-9 max-w-2xl mx-auto leading-relaxed">{subtitle}</p>
        <div className="flex flex-wrap items-center justify-center gap-4">
          <Link href={primaryCta.href} className="group inline-block">
            <ShimmerButton
              background="#ffffff"
              shimmerColor="rgba(1, 66, 81, 0.25)"
              className="px-9 py-3.5 text-base !text-[#014251] font-bold shadow-lg"
            >
              <span>{primaryCta.label}</span>
              <KineticArrow className="h-4 w-4" />
            </ShimmerButton>
          </Link>
          {secondaryCta && (
            <Link
              href={secondaryCta.href}
              className="inline-flex items-center justify-center rounded-full border border-white/25 bg-white/[0.06] px-7 py-3.5 text-sm sm:text-base font-semibold text-white transition-all hover:border-white/45 hover:bg-white/[0.12]"
            >
              {secondaryCta.label}
            </Link>
          )}
        </div>
      </Reveal>
    </section>
  );
}
