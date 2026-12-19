import { useState } from 'react';
import {
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';

import { type Draft, type Letter, useLocalMail } from './useLocalMail';

type Folder = 'Inbox' | 'Drafts' | 'Sent' | 'Archive';
const folders: Folder[] = ['Inbox', 'Drafts', 'Sent', 'Archive'];
const money = (c: number) => '$' + (c / 100).toFixed(2);
const belongs = (row: Letter, folder: Folder) => {
  if (row.archived) return folder === 'Archive';
  if (row.stage === 'inbox') return folder === 'Inbox';
  if (row.stage === 'review') return folder === 'Drafts';
  return folder === 'Sent';
};
const empty = (box: string): Draft => ({
  box,
  to: '',
  subject: '',
  parent: '',
  body: '',
  request: Date.now().toString(36) + '-' + Math.random().toString(36).slice(2),
});
function Action({
  name,
  go,
  disabled,
  solid = false,
}: {
  name: string;
  go: () => void;
  disabled?: boolean;
  solid?: boolean;
}) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={name}
      onPress={go}
      disabled={disabled}
      style={[styles.action, solid && styles.solid, disabled && styles.dim]}
    >
      <Text style={[styles.label, solid && styles.white]}>{name}</Text>
    </Pressable>
  );
}

export function PlanetMailView({ onBack }: { onBack: () => void }) {
  const { data, working, error, call, disconnect } = useLocalMail();
  const [link, setLink] = useState('');
  const [folder, setFolder] = useState<Folder>('Inbox');
  const [selected, setSelected] = useState('');
  const [draft, setDraft] = useState<Draft>();
  const [query, setQuery] = useState('');
  const row = data?.letters.find((r) => r.uid === selected);
  const canDraft = data?.boxes.filter((b) => b.mode === 'review') ?? [];
  const rows = (data?.letters ?? [])
    .filter(
      (x) =>
        belongs(x, folder) &&
        [x.peer, x.subject, x.box, x.body]
          .join(' ')
          .toLowerCase()
          .includes(query.toLowerCase())
    )
    .sort((a, b) => b.rank - a.rank);
  const related =
    row?.mid && row.stage === 'inbox'
      ? data?.letters.find(
          (m) =>
            m.parent === row.mid &&
            m.box === row.box &&
            m.peer === row.peer &&
            m.stage === 'review'
        )
      : undefined;
  const plan = data?.plan;
  const cost = plan ? money(plan.price) : 'free';
  const blocked =
    plan &&
    (plan.paused ||
      !plan.available ||
      plan.today >= plan.daily ||
      plan.month >= plan.monthly);
  const canSend =
    row &&
    data?.boxes.some(
      (b) => b.id === row.box && b.mode === 'review' && b.epoch === row.epoch
    );
  function reset(next: Folder) {
    setSelected('');
    setDraft(undefined);
    setQuery('');
    setFolder(next);
  }
  async function connect() {
    const result = await call({ op: 'snapshot' }, link);
    if (result) setLink('');
  }
  async function open(m: Letter) {
    if (m.unread)
      await call({ op: 'flag', box: m.box, uid: m.uid, flag: 'read' });
    setSelected(m.uid);
  }
  async function save() {
    if (!draft) return;
    const result = await call({ op: 'draft', ...draft });
    if (result?.uid) {
      reset('Drafts');
      setSelected(result.uid);
    }
  }
  async function send() {
    if (!row || row.stage !== 'review' || !canSend || blocked) return;
    const result = await call({
      op: 'send',
      box: row.box,
      uid: row.uid,
      version: row.version,
      confirm: 'send-once',
      to: row.peer,
      subject: row.subject,
      parent: row.parent,
      body: row.body,
      tier: plan?.tier,
      price: plan?.price ?? 0,
    });
    if (result && result.stage !== 'rejected') {
      reset('Sent');
      setSelected(row.uid);
    }
  }
  async function move() {
    if (!row) return;
    if (
      await call({
        op: 'flag',
        flag: row.archived ? 'restore' : 'archive',
        box: row.box,
        uid: row.uid,
      })
    )
      setSelected('');
  }
  async function change() {
    if (
      await call({
        op: 'snapshot',
        scope: data?.scope === 'garden' ? 'hosted' : 'garden',
      })
    )
      reset('Inbox');
  }
  function write(m?: Letter) {
    const first = canDraft[0];
    if (!first) return;
    const base = empty(m?.box ?? first.id);
    if (!m) {
      setDraft(base);
      return;
    }
    const edit = m.stage === 'review';
    setDraft({
      ...base,
      to: m.peer,
      subject: edit ? m.subject : 'Re: ' + m.subject.replace(/^(re:\s*)+/i, ''),
      parent: edit ? m.parent : m.mid,
      body: edit ? m.body : '',
      ...(edit ? { uid: m.uid, version: m.version } : {}),
    });
  }
  return (
    <View style={styles.app} testID="PlanetMail">
      <View style={styles.header}>
        <Action
          name={draft ? 'Cancel' : row ? 'List' : 'Back'}
          disabled={working}
          go={() =>
            draft ? setDraft(undefined) : row ? setSelected('') : onBack()
          }
        />
        <Text style={styles.title}>
          {draft ? 'Compose' : row?.stage === 'review' ? 'Review' : 'Mail'}
        </Text>
        {data ? (
          <Action
            name="Refresh"
            disabled={working || !!draft}
            go={() => call({ op: 'snapshot' })}
          />
        ) : null}
      </View>
      <ScrollView
        key={selected + String(!!draft)}
        keyboardShouldPersistTaps="handled"
        contentContainerStyle={styles.body}
      >
        {error ? (
          <Text accessibilityRole="alert" style={styles.error}>
            {error}
          </Text>
        ) : null}
        {!data ? (
          <View style={styles.section}>
            <Text style={styles.heading}>Connect test planets</Text>
            <Text style={styles.meta}>
              Paste the private local link from the mail launcher. Only .test
              addresses and test stamps work here.
            </Text>
            <TextInput
              secureTextEntry
              autoCapitalize="none"
              autoCorrect={false}
              accessibilityLabel="Local mail link"
              style={styles.input}
              value={link}
              onChangeText={setLink}
              placeholder="http://127.0.0.1:…"
            />
            <Action
              name="Connect"
              go={connect}
              solid
              disabled={working || !link}
            />
          </View>
        ) : draft ? (
          <View style={styles.section}>
            <Text style={styles.meta}>
              From {draft.box}@{data.domain}
            </Text>
            {!draft.uid && !draft.parent ? (
              <View style={styles.line}>
                {canDraft.map((b) => (
                  <Action
                    key={b.id}
                    name={b.id}
                    solid={draft.box === b.id}
                    go={() => setDraft({ ...draft, box: b.id })}
                  />
                ))}
              </View>
            ) : null}
            <TextInput
              autoCapitalize="none"
              autoCorrect={false}
              accessibilityLabel="Recipient"
              placeholder={'To · ' + data.peerDomain}
              keyboardType="email-address"
              value={draft.to}
              editable={!draft.parent && !working}
              style={styles.input}
              onChangeText={(to) => setDraft({ ...draft, to })}
            />
            <TextInput
              accessibilityLabel="Subject"
              value={draft.subject}
              editable={!working}
              placeholder="Subject"
              style={styles.input}
              onChangeText={(subject) => setDraft({ ...draft, subject })}
            />
            <TextInput
              accessibilityLabel="Body"
              multiline
              value={draft.body}
              editable={!working}
              placeholder="Write a message"
              style={[styles.input, styles.bodyInput]}
              onChangeText={(body) => setDraft({ ...draft, body })}
            />
            <Action name="Save and review" go={save} solid disabled={working} />
          </View>
        ) : row ? (
          <View style={styles.section}>
            <Text style={styles.heading}>{row.subject}</Text>
            <Text selectable style={styles.meta}>
              From{' '}
              {row.stage === 'inbox' ? row.peer : row.box + '@' + data.domain}
              {'\n'}To{' '}
              {row.stage === 'inbox' ? row.box + '@' + data.domain : row.peer}
            </Text>
            <Text selectable style={styles.message}>
              {row.body}
            </Text>
            {row.stage === 'review' ? (
              <>
                <Text style={styles.meta}>
                  {row.author === 'bot' ? 'Proposed by ' + row.box + ' · ' : ''}
                  {plan
                    ? plan.tier === 'shared'
                      ? 'Shared relay can read this message'
                      : 'Dedicated route'
                    : 'Self-hosted'}
                  {'\n'}
                  {plan
                    ? 'One test stamp · ' + plan.available + ' available'
                    : 'No postage'}
                </Text>
                {blocked || !canSend ? (
                  <Text style={styles.error}>
                    Check the mailbox permissions, limits and stamp balance.
                  </Text>
                ) : null}
                <View style={styles.line}>
                  <Action
                    name="Edit"
                    go={() => write(row)}
                    disabled={working}
                  />
                  <Action
                    name={'Approve and send · ' + cost}
                    go={send}
                    solid
                    disabled={working || !!blocked || !canSend}
                  />
                </View>
              </>
            ) : (
              <>
                <Text style={styles.meta}>
                  {row.stage === 'accepted'
                    ? 'Accepted by the other planet'
                    : row.stage}
                </Text>
                <View style={styles.line}>
                  {related ? (
                    <Action
                      name={'Review ' + related.box + ' draft'}
                      go={() => open(related)}
                      solid
                      disabled={working}
                    />
                  ) : row.stage === 'inbox' && canSend ? (
                    <Action
                      name="Reply"
                      go={() => write(row)}
                      solid
                      disabled={working}
                    />
                  ) : null}
                  <Action
                    name={row.archived ? 'Restore' : 'Archive'}
                    go={move}
                    disabled={working}
                  />
                </View>
              </>
            )}
          </View>
        ) : (
          <View style={styles.section}>
            <Text style={styles.meta}>
              {data.ship} ·{' '}
              {plan
                ? plan.available +
                  ' stamps · ' +
                  plan.today +
                  '/' +
                  plan.daily +
                  ' today'
                : 'Self-hosted · no postage'}
            </Text>
            <View style={styles.line}>
              {folders.map((k) => (
                <Action
                  key={k}
                  name={k}
                  solid={k === folder}
                  go={() => reset(k)}
                  disabled={working}
                />
              ))}
            </View>
            <TextInput
              accessibilityLabel="Search mail"
              placeholder="Search"
              style={styles.input}
              value={query}
              onChangeText={setQuery}
            />
            <View style={styles.line}>
              <Action
                name="Compose"
                go={() => write()}
                solid
                disabled={working || !canDraft.length}
              />
              <Action name="Switch planet" go={change} disabled={working} />
              <Action
                name="Disconnect"
                go={() => {
                  disconnect();
                  reset('Inbox');
                }}
                disabled={working}
              />
            </View>
            {rows.length === 0 ? (
              <Text style={styles.meta}>No messages in this view.</Text>
            ) : null}
            {rows.map((m) => (
              <Pressable
                key={m.uid}
                accessibilityRole="button"
                accessibilityLabel={m.subject}
                disabled={working}
                style={styles.item}
                onPress={() => open(m)}
              >
                <Text style={styles.meta} numberOfLines={1}>
                  {m.box} · {m.peer}
                </Text>
                <Text numberOfLines={1} style={styles.subject}>
                  {m.unread ? '●  ' : ''}
                  {m.subject}
                </Text>
                <Text numberOfLines={1} style={styles.meta}>
                  {m.body.replace(/\s+/g, ' ')}
                </Text>
              </Pressable>
            ))}
          </View>
        )}
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  app: { flex: 1, backgroundColor: '#fff' },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    padding: 14,
    borderBottomWidth: 1,
    borderColor: '#ececec',
  },
  title: { fontWeight: '600', fontSize: 20, flex: 1, color: '#242527' },
  heading: { fontSize: 23, fontWeight: '600', color: '#171819' },
  body: {
    padding: 18,
    paddingBottom: 48,
    width: '100%',
    maxWidth: 790,
    alignSelf: 'center',
  },
  section: { gap: 14 },
  meta: { fontSize: 13, lineHeight: 19, color: '#616875' },
  error: { color: '#952822', fontSize: 14, marginBottom: 12 },
  line: { flexDirection: 'row', flexWrap: 'wrap', gap: 7 },
  action: {
    paddingVertical: 10,
    paddingHorizontal: 11,
    minHeight: 39,
    borderRadius: 9,
    backgroundColor: '#f0f2f6',
    alignItems: 'center',
    justifyContent: 'center',
  },
  solid: { backgroundColor: '#2453b9' },
  white: { color: '#fff' },
  dim: { opacity: 0.45 },
  label: { color: '#20242b', fontSize: 13, fontWeight: '600' },
  input: {
    borderWidth: 1,
    borderColor: '#dfe1e5',
    padding: 11,
    fontSize: 16,
    color: '#202324',
    borderRadius: 10,
  },
  bodyInput: { minHeight: 140, textAlignVertical: 'top' },
  item: {
    borderBottomWidth: 1,
    borderColor: '#e5e8ee',
    paddingBottom: 12,
    gap: 4,
  },
  subject: { fontSize: 16, fontWeight: '500', color: '#1b1c20' },
  message: {
    fontSize: 16,
    lineHeight: 25,
    color: '#272c33',
    marginVertical: 10,
  },
});
