"use client";
// 화면 밖에서 시작한 움직임을 보일 때까지 멈춰 둔다. 첫 화면 아래 결과 예시(도장 찍기)가 아무도 못 본 채 끝나지 않게 한다(검토 권고).
// - 서버가 그린 처음 모양은 그대로 움직인다. 그래서 자바스크립트가 늦거나 없어도 글은 보인다.
// - 브라우저에서 화면 밖이면 data-wait를 붙여 멈춘다(globals.css). 보이면 떼어 남은 시간부터 이어서 돈다.
// - '동작 줄이기' 설정이면 움직임이 처음부터 없으니 이 부품은 아무 일도 하지 않는 셈이다.
import { useEffect, useRef, type ReactNode } from "react";

export default function PlayWhenSeen({ children, className }: { children: ReactNode; className?: string }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    const io = new IntersectionObserver(([e]) => {
      el.toggleAttribute("data-wait", !e.isIntersecting);
      if (e.isIntersecting) io.disconnect();                     // 한 번 보이면 끝 — 다시 멈추지 않는다
    }, { threshold: 0.35 });
    io.observe(el);
    return () => io.disconnect();
  }, []);
  return <div ref={ref} className={className} data-testid="play-when-seen">{children}</div>;
}
