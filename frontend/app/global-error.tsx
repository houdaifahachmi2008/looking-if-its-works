"use client";

import { useEffect } from "react";
import { reportClientError } from "@/components/error-reporter";

/** Last-resort error boundary for rendering errors: reports the error and offers a reload. */
export default function GlobalError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  useEffect(() => { reportClientError(error.message, error.stack, error.digest); }, [error]);
  return (
    <html lang="nl">
      <body style={{ fontFamily: "system-ui, sans-serif", padding: 40 }}>
        <h1>Er ging iets mis · Une erreur s&apos;est produite · Something went wrong</h1>
        <p>The error has been reported. / De fout werd gemeld. / L&apos;erreur a été signalée.</p>
        <button onClick={() => reset()} style={{ marginTop: 16, padding: "8px 16px" }}>Opnieuw · Réessayer · Retry</button>
      </body>
    </html>
  );
}
