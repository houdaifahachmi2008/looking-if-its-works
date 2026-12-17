import type { NextConfig } from "next";

const API_URL = process.env.API_URL || "http://localhost:8000";

const nextConfig: NextConfig = {
  // The browser only talks to this origin; /api is proxied to the FastAPI backend, so the
  // httpOnly session cookie stays first-party and no API key ever reaches the frontend.
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_URL}/api/:path*` }];
  },
  async headers() {
    return [{
      source: "/:path*",
      headers: [
        { key: "X-Frame-Options", value: "DENY" },
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
        { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
        // 'unsafe-inline' for scripts is needed by Next.js' inline bootstrap without per-request nonces; all
        // other sources are locked down (no third-party scripts, no plugins, no framing, no form posts elsewhere).
        { key: "Content-Security-Policy", value: [
          "default-src 'self'", "script-src 'self' 'unsafe-inline'", "style-src 'self' 'unsafe-inline'",
          "img-src 'self' blob: data:", "font-src 'self' data:", "connect-src 'self'", "frame-src 'self' blob:",
          "object-src 'none'", "base-uri 'self'", "form-action 'self'", "frame-ancestors 'none'",
        ].join("; ") },
        ...(process.env.NODE_ENV === "production" ? [{ key: "Strict-Transport-Security", value: "max-age=63072000; includeSubDomains" }] : []),
      ],
    }];
  },
  poweredByHeader: false,
};

export default nextConfig;
