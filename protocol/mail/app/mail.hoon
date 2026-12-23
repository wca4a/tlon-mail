::  Planet mail. The ship owns the directory, policies, flags, drafts,
::  original wire messages and terminal receipts. No hosting account,
::  stamps, IP leases or payment fields are part of this protocol.
::
/+  default-agent
|%
+$  card  card:agent:gall
+$  slot  [box=@t uid=@t]
+$  permission  [mode=@t epoch=@ud kind=@t]
+$  phase  ?(%inbox %review %queued %sending %accepted %failed %uncertain %discarded)
+$  letter
  $:  peer=@t  subject=@t  body=@t  mid=@t  parent=@t  raw=@t
      stage=phase  author=@t  created=@t  rank=@ud
      unread=?  filed=?  epoch=@ud  ver=@ud
      files=@t  bundle=@t  wire=@t  step=@t  reply=@t
  ==
+$  state-4
  $:  %4  letters=(map slot letter)  rights=(map @t permission)
      pending=(map @t slot)  serial=@ud  nonce=@t  result=@t
      seen=(map slot @t)  queue=(list slot)
      restored=(map @t @t)  ranks=(map @ud slot)
  ==
+$  arrival  [uid=@t target=@t generation=@ud sender=@t lines=(list @t)]
++  home
  |=  ship-id=ship
  ^-  @t
  ?:(=(~sampel-palnet ship-id) 'sampel-palnet.bots.test' 'garden.test')
++  alias
  |=  [ship-id=ship target=@t]
  ^-  @t
  =/  at  (find "@" (trip target))
  ?~  at  ''
  ?:  |(=(0 u.at) (gth u.at 32))  ''
  ?.  =((home ship-id) (rsh [3 +(u.at)] target))  ''
  =/  box=@t  (end [3 u.at] target)
  ?.  (levy (trip box) |=(ch=@ |(&((gte ch 'a') (lte ch 'z')) &((gte ch '0') (lte ch '9')) =('-' ch))))
    ''
  ?:  |(=('postmaster' box) =('abuse' box))  ''
  box
++  grant
  |=  [rights=(map @t permission) box=@t]
  ^-  permission
  (~(gut by rights) box ['off' 0 ''])
++  field
  |=  [j=json name=@t]
  ^-  @t
  ?>  ?=(%o -.j)
  (so:dejs:format (~(got by p.j) name))
++  view
  |=  [k=slot msg=letter]
  ^-  json
  %-  pairs:enjs:format
  :~  ['uid' %s uid.k]
      ['box' %s box.k]
      ['peer' %s peer.msg]
      ['subject' %s subject.msg]
      ['mid' %s mid.msg]
      ['parent' %s parent.msg]
      ['body' %s body.msg]
      ['wire' %s wire.msg]
      ['files' %s files.msg]
      ['bundle' %s bundle.msg]
      ['smtpPhase' %s step.msg]
      ['smtpCode' %s reply.msg]
      ['stage' %s stage.msg]
      ['author' %s author.msg]
      ['created' %s created.msg]
      ['rank' %s (scot %ud rank.msg)]
      ['epoch' %s (scot %ud epoch.msg)]
      ['version' %s (scot %ud ver.msg)]
      ['unread' %b unread.msg]
      ['archived' %b filed.msg]
  ==
::  A stable rank cursor keeps each scry bounded even as new mail lands.
::  The wire body has a separate one-message scry.
++  page
  |=  [s=state-4 cursor=@ud]
  ^-  json
  =/  boxes=(list json)
    %+  turn  ~(tap by rights.s)
    |=  [key=@t perm=permission]
    %-  pairs:enjs:format
    :~  ['id' %s key]
        ['mode' %s mode.perm]
        ['kind' %s kind.perm]
        ['epoch' %s (scot %ud epoch.perm)]
    ==
  =|  rows=(list json)
  =|  count=@ud
  =/  pos  (min serial.s cursor)
  |-
  ^-  json
  ?:  |(=(0 pos) =(32 count))
    %-  pairs:enjs:format
    :~  ['schema' %s '2']
        ['boxes' %a boxes]
        ['letters' %a (flop rows)]
        ['next' %s (scot %ud pos)]
    ==
  =/  k  (~(got by ranks.s) pos)
  =/  row  (view k (~(got by letters.s) k))
  $(pos (dec pos), count +(count), rows [row rows])
::  Exactly one SMTP exchange per planet. Approvals wait in durable FIFO
::  order. No job leaves here after its permission has changed. A restart
::  cancels queued approvals so a move cannot change a pending route.
++  advance
  |=  [st=state-4 domain=@t reboot=?]
  ^-  (quip card state-4)
  ?:  !=(~ pending.st)  [~ st]
  |-
  ^-  (quip card state-4)
  =/  waiting  queue.st
  ?~  waiting  [~ st]
  =/  k  i.waiting
  =.  queue.st  t.waiting
  =/  msg  (~(got by letters.st) k)
  =/  perm  (grant rights.st box.k)
  ?>  =(%queued stage.msg)
  ?:  |(reboot !=('review' mode.perm) !=(epoch.msg epoch.perm))
    =.  msg  msg(stage %failed, step 'queue', reply ?:(reboot 'restart' 'policy-changed'))
    $(letters.st (~(put by letters.st) k msg))
  =/  target  (rap 3 ~[box.k '@' domain])
  =/  job  [%post uid.k target peer.msg parent.msg subject.msg body.msg bundle.msg]
  =/  send=card  [%pass /post %arvo %smtp %meta !>(job)]
  :-  ~[send]
  %_  st
    letters  (~(put by letters.st) k msg(stage %sending))
    pending  (~(put by pending.st) uid.k k)
  ==
--
=|  state-4
=*  state  -
^-  agent:gall
|_  =bowl:gall
+*  this  .
    def  ~(. (default-agent this %.n) bowl)
++  on-init  [~ this]
++  on-save  !>(state)
++  on-load
  |=  old=vase
  ^-  (quip card _this)
  [~ this(state !<(state-4 old))]
++  on-poke
  |=  [=mark =vase]
  ^-  (quip card _this)
  ?>  =(src our):bowl
  =/  when=@t  (scot %da now.bowl)
  ?:  =(%noun mark)
    ?>  =(/smtp sap.bowl)
    ?:  ?=([%receipt *] q.vase)
      =/  rec  !<([%receipt uid=@t status=?(%accepted %failed %uncertain) step=@t reply=@t reboot=?] vase)
      =/  k  (~(got by pending) uid.rec)
      =/  msg  (~(got by letters) k)
      ?>  =(%sending stage.msg)
      =.  msg  msg(stage status.rec, step step.rec, reply reply.rec)
      =.  letters  (~(put by letters) k msg)
      =.  pending  (~(del by pending) uid.rec)
      =^  cards  state  (advance state (home our.bowl) reboot.rec)
      [cards this]
    ::  Race-free recipient check at the commit point. No automatic action.
    =/  a  !<(arrival vase)
    =/  box  (alias our.bowl target.a)
    ?>  !=('' box)
    =/  perm  (grant rights box)
    ?>  &(!=('off' mode.perm) =(generation.a epoch.perm))
    =/  k=slot  [box uid.a]
    ?>  &(!=('' uid.a) (lte (met 3 uid.a) 64))
    ?>  !(~(has by letters) k)
    =/  wire-text  (rap 3 (turn lines.a |=(row=@t (cat 3 row '\0d\0a'))))
    ?>  (lte (met 3 wire-text) 2.097.152)
    =.  serial  +(serial)
    =/  msg=letter
      [sender.a '' '' '' '' wire-text %inbox 'remote' when serial & | epoch.perm 1 '[]' '' '' '' '']
    [~ this(letters (~(put by letters) k msg), ranks (~(put by ranks) serial k))]
  ?>  =(%json mark)
  =/  j  !<(json vase)
  =.  nonce  (field j 'nonce')
  =/  op  (field j 'op')
  =/  target  (field j 'mailbox')
  =/  box  (alias our.bowl target)
  ?:  =('' box)  [~ this(result 'unknown-mailbox')]
  =/  perm  (grant rights box)
  ?:  =('policy' op)
    =/  next  (field j 'mode')
    =/  kind  (field j 'kind')
    ?.  |(=('off' next) =('receive' next) =('review' next))  [~ this(result 'bad-policy')]
    ?.  |(=('human' kind) =('bot' kind))  [~ this(result 'bad-kind')]
    ?:  &(!=(0 epoch.perm) !=(kind kind.perm))  [~ this(result 'reserved')]
    ?:  &(!=(0 epoch.perm) =(next mode.perm))  [~ this(result 'unchanged')]
    =/  new=permission  [next +(epoch.perm) kind]
    [~ this(rights (~(put by rights) box new), result 'updated')]
  =/  k=slot  [box (field j 'uid')]
  =/  found  (~(get by letters) k)
  ::  Drop the in-memory copy only after the local store has durably
  ::  written and verified the original message. Attachments are in that wire.
  ?:  =('pack' op)
    ?~  found  [~ this(result 'missing')]
    =/  msg  u.found
    =/  wire  (field j 'wire')
    ?.  &(=(%inbox stage.msg) =('' wire.msg) =(64 (met 3 wire)))
      [~ this(result 'wrong-phase')]
    [~ this(letters (~(put by letters) k msg(raw '', wire wire)), result 'packed')]
  ::  Import is a local, owner-only historical operation. Never recreate
  ::  a dispatch, a pending receipt, an identity grant or a bot capability.
  ?:  =('restore' op)
    =/  key  (field j 'key')
    =/  prior  (~(get by restored) key)
    ?^  prior  [~ this(result u.prior)]
    ?.  !=(0 epoch.perm)  [~ this(result 'missing-mailbox')]
    =/  part=phase
      ?+  (field j 'stage')  !!
        %review  %review
        %inbox  %inbox
        %failed  %failed
        %uncertain  %uncertain
        %accepted  %accepted
        %discarded  %discarded
      ==
    =.  serial  +(serial)
    =/  id  (rap 3 ~[?:(=(%inbox part) 'import-' 'out-') (scot %ud serial) '-' nonce])
    =/  restored-msg=letter
      :*  (field j 'peer')  (field j 'subject')  (field j 'body')  (field j 'mid')  (field j 'parent')  ''
          part  ?:(=(%inbox part) 'remote' 'owner')  (field j 'created')  serial
          =('yes' (field j 'unread'))  =('yes' (field j 'archived'))  ?:(=(%review part) 0 epoch.perm)  1
          (field j 'files')  (field j 'bundle')  (field j 'wire')  (field j 'smtpPhase')  (field j 'smtpCode')
      ==
    =.  ranks  (~(put by ranks) serial [box id])
    [~ this(letters (~(put by letters) [box id] restored-msg), restored (~(put by restored) key id), result id)]
  ?:  =('flag' op)
    ?~  found  [~ this(result 'missing')]
    =/  msg  u.found
    =/  flag  (field j 'flag')
    =.  msg
      ?+  flag  !!
        %read      msg(unread |)
        %unread    msg(unread &)
        %archive   msg(filed &)
        %restore   msg(filed |)
        %discard   ?>  =(%review stage.msg)
                   msg(stage %discarded)
      ==
    [~ this(letters (~(put by letters) k msg), result 'updated')]
  ?:  =('off' mode.perm)  [~ this(result 'off')]
  ?.  =('review' mode.perm)  [~ this(result 'receive-only')]
  ?:  |(=('compose' op) =('edit' op))
    =/  addr  (field j 'to')
    =/  text  (field j 'body')
    =/  subj  (field j 'subject')
    =/  parent  (field j 'parent')
    =/  author  (field j 'author')
    =/  files  (field j 'files')
    =/  bundle  (field j 'bundle')
    ?.  &((lte (met 3 files) 8.192) ?:(=('[]' files) =('' bundle) =(64 (met 3 bundle))))
      [~ this(result 'bad-files')]
    ?:  |(&(=('' text) =('' bundle)) (gth (met 3 text) 1.600) (gth (met 3 subj) 480) (gth (met 3 addr) 254) (gth (met 3 parent) 240))
      [~ this(result 'bad-draft')]
    ?.  |(=('owner' author) &(=('bot' author) =('bot' kind.perm)))
      [~ this(result 'invalid-author')]
    ?:  =('edit' op)
      ?~  found  [~ this(result 'missing')]
      =/  old  u.found
      ?.  &(=('owner' author) ?=(?(%review %failed) stage.old))  [~ this(result 'wrong-phase')]
      ?.  =((scot %ud ver.old) (field j 'version'))  [~ this(result 'stale')]
      =/  next=letter
        [addr subj text '' parent '' %review author when rank.old | | epoch.perm +(ver.old) files bundle '' '' '']
      [~ this(letters (~(put by letters) k next), result 'updated')]
    =/  request=slot  [box (field j 'request')]
    =/  prior  (~(get by seen) request)
    ?^  prior
      =/  old  (~(got by letters) [box u.prior])
      ?.  ?&  =(author author.old)  =(epoch.perm epoch.old)
              =(addr peer.old)  =(subj subject.old)  =(text body.old)
              =(parent parent.old)  =(files files.old)  =(bundle bundle.old)
          ==
        [~ this(result 'request-conflict')]
      [~ this(result u.prior)]
    ::  A bot cannot propose another answer to a message after an owner
    ::  took over its draft. No private owner text is returned to the bot.
    =/  handled
      ?.  &(=('bot' author) !=('' parent))  %.n
      %+  lien  ~(tap by letters)
      |=  [where=slot prev=letter]
      ?&  =(box box.where)  =(parent parent.prev)
          ?=(?(%review %queued %sending %accepted %uncertain) stage.prev)
      ==
    ?:  handled  [~ this(result 'already-handled')]
    =.  serial  +(serial)
    =/  did  (rap 3 ~['out-' (scot %ud serial) '-' nonce])
    =/  dk=slot  [box did]
    =/  draft=letter
      [addr subj text '' parent '' %review author when serial | | epoch.perm 1 files bundle '' '' '']
    =.  ranks  (~(put by ranks) serial dk)
    [~ this(letters (~(put by letters) dk draft), seen (~(put by seen) request did), result did)]
  ?.  =('send' op)  [~ this(result 'unknown-operation')]
  ?~  found  [~ this(result 'missing')]
  =/  msg  u.found
  ?.  =(%review stage.msg)  [~ this(result 'wrong-phase')]
  ?.  =(epoch.msg epoch.perm)  [~ this(result 'policy-changed')]
  ?.  ?&  =(body.msg (field j 'body'))
          =(peer.msg (field j 'to'))
          =(parent.msg (field j 'parent'))
          =(subject.msg (field j 'subject'))
          =(files.msg (field j 'files'))
          =(bundle.msg (field j 'bundle'))
          =((scot %ud ver.msg) (field j 'version'))
      ==
    [~ this(result 'stale')]
  =/  ref=@t  (rap 3 ~['<mail-' uid.k '@' (home our.bowl) '>'])
  ?:  (gte (lent queue) 32)  [~ this(result 'queue-full')]
  =.  msg  msg(stage %queued, mid ref, created when)
  =.  letters  (~(put by letters) k msg)
  =.  queue  (snoc queue k)
  =.  result  'submitted'
  =^  cards  state  (advance state (home our.bowl) %.n)
  [cards this]
++  on-peek
  |=  =path
  ^-  (unit (unit cage))
  ?>  =(src our):bowl
  ?+  path  ~
      [%x %v1 %accept @ ~]
    =/  who  (alias our.bowl i.t.t.t.path)
    =/  perm  (grant rights who)
    =/  epoch=@ud  ?:(=('off' mode.perm) 0 epoch.perm)
    ``noun+!>(epoch)
      [%x %v1 %result ~]
    =/  res  (pairs:enjs:format ~[['nonce' %s nonce] ['result' %s result]])
    ``json+!>(res)
      [%x %v1 %raw @ @ ~]
    =/  got  (~(get by letters) [i.t.t.t.path i.t.t.t.t.path])
    ?~  got  ~
    =/  res=json  [%s raw.u.got]
    ``json+!>(res)
      [%x %v1 %snapshot ~]
    =/  res  (page state serial)
    ``json+!>(res)
      [%x %v1 %page @ ~]
    =/  res  (page state (slav %ud i.t.t.t.path))
    ``json+!>(res)
  ==
++  on-agent  on-agent:def
++  on-watch  on-watch:def
++  on-leave  on-leave:def
++  on-arvo  on-arvo:def
++  on-fail  on-fail:def
--
