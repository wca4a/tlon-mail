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
export type Upload = { name: string; size: number; type: string; data: string };
export type Attachment = Omit<Upload, 'data'> & { sha256: string };
export type Download = Attachment & { data: string };
export type Letter = {
  attachments: Attachment[];
  failureKind?: 'temporary' | 'permanent' | 'protocol' | 'local';
  smtpPhase?: string;
  smtpCode?: string;
  uid: string;
  box: string;
  peer: string;
  subject: string;
  body: string;
  stage:
    | 'inbox'
    | 'review'
    | 'accepted'
    | 'queued'
    | 'sending'
    | 'failed'
    | 'uncertain';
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
  retryOf?: string;
  attachments: (Attachment | Upload)[];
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
      attachments: Attachment[];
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
  const download = useCallback(
    async (row: Letter, index: number) => {
      const auth = session.current;
      const file = row.attachments[index];
      if (!auth || !file || active.current) return;
      active.current = true;
      setWorking(true);
      setError('');
      try {
        const result = await fetch(auth.url, {
          method: 'POST',
          credentials: 'omit',
          redirect: 'error',
          headers: {
            'Content-Type': 'application/json',
            Authorization: 'Bearer ' + auth.key,
          },
          body: JSON.stringify({
            scope: data?.scope,
            op: 'attachment',
            box: row.box,
            uid: row.uid,
            index,
            sha256: file.sha256,
          }),
        });
        const next = (await result.json()) as Download & { error?: string };
        if (auth !== session.current) return;
        if (
          !result.ok ||
          next.sha256 !== file.sha256 ||
          next.size !== file.size ||
          next.name !== file.name ||
          typeof next.data !== 'string'
        ) {
          throw Error(next.error ?? 'The file changed. Refresh and try again.');
        }
        return next;
      } finally {
        active.current = false;
        setWorking(false);
      }
    },
    [data?.scope]
  );
  return { data, error, working, disconnect, call, download };
}
