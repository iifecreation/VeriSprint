"use client";

import { useLayoutEffect, useRef, type ReactNode } from "react";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";

function shouldReduceMotion(): boolean {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") return true;
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/**
 * Scroll-triggered GSAP entrance using compositor-only transform/opacity
 * synchronized with Lenis + ScrollTrigger. Safely settles immediately under
 * reduced motion or when opened in a background tab.
 */
export function Reveal({
  children,
  delay = 0,
  y = 24,
  className = "",
  as: Component = "div",
}: {
  children: ReactNode;
  delay?: number;
  y?: number;
  className?: string;
  as?: "div" | "li";
}) {
  const elRef = useRef<HTMLDivElement & HTMLLIElement>(null);

  useLayoutEffect(() => {
    if (shouldReduceMotion()) return;
    gsap.registerPlugin(ScrollTrigger);

    const ctx = gsap.context(() => {
      if (!elRef.current) return;

      const tween = gsap.fromTo(
        elRef.current,
        { opacity: 0, y, scale: 0.985 },
        {
          opacity: 1,
          y: 0,
          scale: 1,
          duration: 0.72,
          delay,
          ease: "power3.out",
          clearProps: "transform",
          scrollTrigger: {
            trigger: elRef.current,
            start: "top 90%",
            once: true,
          },
        }
      );

      const snapIfHidden = () => {
        if (document.hidden) tween.progress(1);
      };
      document.addEventListener("visibilitychange", snapIfHidden);
      snapIfHidden();

      return () => document.removeEventListener("visibilitychange", snapIfHidden);
    }, elRef);

    return () => ctx.revert();
  }, [delay, y]);

  if (Component === "li") {
    return (
      <li ref={elRef} className={className}>
        {children}
      </li>
    );
  }

  return (
    <div ref={elRef} className={className}>
      {children}
    </div>
  );
}

/**
 * Staggered GSAP ScrollTrigger card group — cascades child cards across
 * grids in a single coordinated wave.
 */
export function RevealGroup({ children, className = "" }: { children: ReactNode; className?: string }) {
  const groupRef = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    if (shouldReduceMotion()) return;
    gsap.registerPlugin(ScrollTrigger);

    const ctx = gsap.context(() => {
      const container = groupRef.current;
      if (!container) return;
      const items = Array.from(container.children) as HTMLElement[];
      if (items.length === 0) return;

      const tween = gsap.fromTo(
        items,
        { opacity: 0, y: 28, scale: 0.97 },
        {
          opacity: 1,
          y: 0,
          scale: 1,
          duration: 0.72,
          stagger: 0.08,
          ease: "power3.out",
          clearProps: "transform",
          scrollTrigger: {
            trigger: container,
            start: "top 88%",
            once: true,
          },
        }
      );

      const snapIfHidden = () => {
        if (document.hidden) tween.progress(1);
      };
      document.addEventListener("visibilitychange", snapIfHidden);
      snapIfHidden();

      return () => document.removeEventListener("visibilitychange", snapIfHidden);
    }, groupRef);

    return () => ctx.revert();
  }, []);

  return (
    <div ref={groupRef} className={className}>
      {children}
    </div>
  );
}

export function RevealItem({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={className}>{children}</div>;
}

export function FadeInOnLoad({
  children,
  delay = 0,
  y = 14,
  className = "",
}: {
  children: ReactNode;
  delay?: number;
  y?: number;
  className?: string;
}) {
  const elRef = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    if (shouldReduceMotion()) return;

    const ctx = gsap.context(() => {
      if (!elRef.current) return;

      const tween = gsap.fromTo(
        elRef.current,
        { opacity: 0, y },
        {
          opacity: 1,
          y: 0,
          duration: 0.75,
          delay,
          ease: "power3.out",
          clearProps: "transform",
        }
      );

      const snapIfHidden = () => {
        if (document.hidden) tween.progress(1);
      };
      document.addEventListener("visibilitychange", snapIfHidden);
      snapIfHidden();

      return () => document.removeEventListener("visibilitychange", snapIfHidden);
    }, elRef);

    return () => ctx.revert();
  }, [delay, y]);

  return (
    <div ref={elRef} className={className}>
      {children}
    </div>
  );
}
