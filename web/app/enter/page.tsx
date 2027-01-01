"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Message } from "@/components/screen";
import { LinkButton } from "@/components/ui";
import { homeOf, sessions, signIn, type ApiError } from "@/lib/api";

/** Signs this tab in as one person of a demo, then opens that person's page. */
export default function Page() {
  const router = useRouter();
  const [error, setError] = useState<ApiError | null>(null);
  useEffect(() => {
    const query = new URLSearchParams(location.search);
    signIn(query.get("op") ?? "", query.get("as") ?? "")
      .then((session) => {
        sessions.save({ ...session, joined: query.has("joined") });
        router.replace(homeOf(session.persona.role, session.operation_id));
      })
      .catch(setError);
  }, [router]);
  if (!error) return <Message title="Signing in" />;
  return (
    <Message title="This link does not work" action={<LinkButton href="/" look="primary">Go to the start page</LinkButton>}>
      {error.message}
    </Message>
  );
}
