import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // 재판소가 첫 화면(/)에서 /court로 옮겨 감(v5 F2, 12-12 사용자 결정) — 예전 흥신소 카드 링크(/?from=공고명)는 그대로 이어 준다
  async redirects() {
    return [{ source: "/", has: [{ type: "query", key: "from" }], destination: "/court", permanent: false }];
  },
};

export default nextConfig;
