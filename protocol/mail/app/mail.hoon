::  Planet mail. The ship owns the directory, policies, flags, drafts,
::  original wire messages and terminal receipts. No hosting account,
::  stamps, IP leases or payment fields are part of this protocol.
::
/+  default-agent
|%
+$  card  card:agent:gall
+$  slot  [box=@t uid=@t]
+$  permission  [mode=@t epoch=@ud kind=@t]
+$  phase  ?(%inbox %review %sending %accepted %failed %uncertain %discarded)
+$  letter
  $:  peer=@t  subject=@t  body=@t  mid=@t  parent=@t  raw=@t
      stage=phase  author=@t  created=@t  rank=@ud
      unread=?  filed=?  epoch=@ud  ver=@ud
  ==
+$  state-3
  $:  %3  letters=(map slot letter)  rights=(map @t permission)
      pending=(map @t slot)  serial=@ud  nonce=@t  result=@t
      seen=(map slot @t)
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
      ['raw' %s raw.msg]
      ['stage' %s stage.msg]
      ['author' %s author.msg]
      ['created' %s created.msg]
      ['rank' %s (scot %ud rank.msg)]
      ['epoch' %s (scot %ud epoch.msg)]
      ['version' %s (scot %ud ver.msg)]
      ['unread' %b unread.msg]
      ['archived' %b filed.msg]
  ==
--
=|  state-3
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
  [~ this(state !<(state-3 old))]
++  on-poke
  |=  [=mark =vase]
  ^-  (quip card _this)
  ?>  =(src our):bowl
  =/  when=@t  (scot %da now.bowl)
  ?:  =(%noun mark)
    ?>  =(/smtp sap.bowl)
    ?:  ?=([%receipt *] q.vase)
      =/  rec  !<([%receipt uid=@t status=?(%accepted %failed %uncertain)] vase)
      =/  k  (~(got by pending) uid.rec)
      =/  msg  (~(got by letters) k)
      ?>  =(%sending stage.msg)
      =.  msg  msg(stage status.rec)
      [~ this(letters (~(put by letters) k msg), pending (~(del by pending) uid.rec))]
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
    ?>  (lte (met 3 wire-text) 16.384)
    =.  serial  +(serial)
    =/  msg=letter
      [sender.a '' '' '' '' wire-text %inbox 'remote' when serial & | epoch.perm 1]
    [~ this(letters (~(put by letters) k msg))]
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
    ?:  =(next mode.perm)  [~ this(result 'unchanged')]
    =/  new=permission  [next +(epoch.perm) kind]
    [~ this(rights (~(put by rights) box new), result 'updated')]
  =/  k=slot  [box (field j 'uid')]
  =/  found  (~(get by letters) k)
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
    ?:  |(=('' text) (gth (met 3 text) 1.600) (gth (met 3 subj) 480) (gth (met 3 addr) 254) (gth (met 3 parent) 240))
      [~ this(result 'bad-draft')]
    ?.  |(=('owner' author) &(=('bot' author) =('bot' kind.perm)))
      [~ this(result 'invalid-author')]
    ?:  =('edit' op)
      ?~  found  [~ this(result 'missing')]
      =/  old  u.found
      ?.  &(=('owner' author) =(%review stage.old))  [~ this(result 'wrong-phase')]
      ?.  =((scot %ud ver.old) (field j 'version'))  [~ this(result 'stale')]
      =/  next=letter
        [addr subj text '' parent '' %review author when rank.old | | epoch.perm +(ver.old)]
      [~ this(letters (~(put by letters) k next), result 'updated')]
    =/  request=slot  [box (field j 'request')]
    =/  prior  (~(get by seen) request)
    ?^  prior  [~ this(result u.prior)]
    =.  serial  +(serial)
    =/  did  (cat 3 'out-' (scot %ud serial))
    =/  dk=slot  [box did]
    =/  draft=letter
      [addr subj text '' parent '' %review author when serial | | epoch.perm 1]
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
          =((scot %ud ver.msg) (field j 'version'))
      ==
    [~ this(result 'stale')]
  =/  ref=@t  (rap 3 ~['<mail-' uid.k '@' (home our.bowl) '>'])
  =/  job  [%post uid.k target peer.msg parent.msg subject.msg body.msg]
  =/  send=card  [%pass /post %arvo %smtp %meta !>(job)]
  =.  msg  msg(stage %sending, mid ref, created when)
  :-  ~[send]
  %_  this
    letters  (~(put by letters) k msg)
    pending  (~(put by pending) uid.k k)
    result   'submitted'
  ==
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
      [%x %v1 %snapshot ~]
    =/  rows  (turn ~(tap by letters) view)
    =/  boxes=(list json)
      %+  turn  ~(tap by rights)
      |=  [key=@t perm=permission]
      %-  pairs:enjs:format
      :~  ['id' %s key]
          ['mode' %s mode.perm]
          ['kind' %s kind.perm]
          ['epoch' %s (scot %ud epoch.perm)]
      ==
    =/  res  (pairs:enjs:format ~[['boxes' %a boxes] ['letters' %a rows]])
    ``json+!>(res)
  ==
++  on-agent  on-agent:def
++  on-watch  on-watch:def
++  on-leave  on-leave:def
++  on-arvo  on-arvo:def
++  on-fail  on-fail:def
--
