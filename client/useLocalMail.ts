import { useCallback, useRef, useState } from 'react';

// This development-only adapter never reads Tlon authentication or writes
// the messenger database. Only the lab's in-memory owner link is accepted.
type Scope = 'hosted' | 'garden';
type Box = {
  id: string;
  kind: 'human' | 'bot';
  mode: 'off' | 'receive' | 'review';
  epoch: string;
};
export type Letter = {
  uid: string;
  box: string;
  peer: string;
  subject: string;
  body: string;
  stage: 'inbox' | 'review' | 'accepted' | 'sending' | 'failed' | 'uncertain';
  rank: number;
  ts: number;
  author: string;
  version: string;
  epoch: string;
  mid: string;
  parent: string;
  unread: boolean;
  archived: boolean;
};
type Plan = {
  price: number;
  tier: 'shared' | 'dedicated';
  today: number;
  daily: number;
  month: number;
  monthly: number;
  available: number;
  paused: boolean;
};
type Mail = {
  scope: Scope;
  ship: string;
  domain: string;
  peerDomain: string;
  boxes: Box[];
  letters: Letter[];
  plan: Plan | null;
  uid?: string;
  stage?: string;
};
type Auth = { url: string; key: string };
export type Draft = {
  box: string;
  to: string;
  subject: string;
  body: string;
  parent: string;
  uid?: string;
  version?: string;
  request: string;
};
type Form =
  | { op: 'snapshot'; scope?: Scope }
  | ({ op: 'draft' } & Draft)
  | {
      op: 'flag';
      flag: 'read' | 'archive' | 'restore';
      uid: string;
      box: string;
    }
  | {
      op: 'send';
      uid: string;
      box: string;
      to: string;
      subject: string;
      body: string;
      parent: string;
      version: string;
      confirm: 'send-once';
      tier?: string;
      price: number;
    };

export function openLocalMail(value: string): Auth {
  const match =
    /^http:\/\/127\.0\.0\.1:([1-9][0-9]{3,4})\/#([a-zA-Z0-9_-]{43})$/.exec(
      value.trim()
    );
  if (!match || Number(match[1]) > 65535 || Number(match[1]) < 1024) {
    throw Error('Use the private loopback link from the Tlon Mail launcher.');
  }
  return { url: `http://127.0.0.1:${match[1]}/api`, key: match[2] };
}

export function useLocalMail() {
  const session = useRef<Auth | null>(null);
  const active = useRef(false);
  const [data, setData] = useState<Mail | null>(null);
  const [error, setError] = useState('');
  const [working, setWorking] = useState(false);
  const disconnect = useCallback(() => {
    session.current = null;
    setData(null);
    setError('');
  }, []);
  const call = useCallback(
    async (form: Form, link?: string): Promise<Mail | undefined> => {
      if (active.current) return;
      setWorking(true);
      active.current = true;
      setError('');
      try {
        const auth = link !== undefined ? openLocalMail(link) : session.current;
        if (!auth) throw Error('Connect to the local mail service first.');
        const result = await fetch(auth.url, {
          method: 'POST',
          credentials: 'omit',
          redirect: 'error',
          headers: {
            'Content-Type': 'application/json',
            Authorization: 'Bearer ' + auth.key,
          },
          body: JSON.stringify({ scope: data?.scope ?? 'hosted', ...form }),
        });
        const next = (await result.json()) as Mail & { error?: string };
        if (
          !result.ok ||
          !Array.isArray(next.letters) ||
          !Array.isArray(next.boxes) ||
          !('plan' in next)
        ) {
          throw Error(next.error ?? 'This is not an owner session.');
        }
        session.current = auth;
        setData(next);
        return next;
      } catch (e) {
        setError(
          e instanceof TypeError
            ? 'Local service unreachable. Refresh before resubmitting.'
            : e instanceof Error
              ? e.message
              : 'Mail unavailable.'
        );
      } finally {
        active.current = false;
        setWorking(false);
      }
    },
    [data?.scope]
  );
  return { data, error, working, disconnect, call };
}
