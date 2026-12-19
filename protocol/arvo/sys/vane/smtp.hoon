::  %smtp. Two fixed test domains. No public DNS or arbitrary destination.
::  All protocol decisions are deterministic Hoon. Only Vere owns sockets.
!:
!?  164
|=  our=ship
=>  |%
    +$  job  [uid=@t src=@t dst=@t parent=@t subject=@t body=@t]
    +$  outcome  ?(%accepted %uncertain %failed)
    +$  exchange
      [phase=?(%greet %hello %offer %start %tls %again %sender %dest %body %commit) j=job]
    +$  task
      $~  [%born ~]
      $%  $>(%born vane-task)
          $>(%init vane-task)
          $>(%trim vane-task)
          $>(%vega vane-task)
          [%open id=@ud]
          [%secu id=@ud]
          [%post j=job]
          [%line id=@ud txt=@t]
          [%many id=@ud rows=(list @t)]
          [%shut id=@ud]
      ==
    +$  gift
      $%  [%live ~]
          [%dial ~]
          [%stls id=@ud txt=@t]
          [%send id=@ud bye=? txt=@t]
          [%sign id=@ud bye=? txt=@t]
          [%read id=@ud txt=@t]
      ==
    +$  note  [%g $>(%deal task:gall)]
    +$  sign  [%gall $>(%unto gift:gall)]
    +$  move  [p=duct q=(wite note gift)]
    +$  session
      $:  stage=?(%new %idle %from %rcpt %data %drain %pending)
          sender=@t  dest=@t  epoch=@ud  size=@ud  count=@ud  lines=(list @t)
      ==
    +$  smtp-state
      $:  %0  hey=duct  seq=@ud  con=(map @ud session)
          client=(unit exchange)  secure=(set @ud)  extended=(set @ud)
      ==
    ++  printable
      |=  [txt=@t limit=@ud]
      ^-  ?
      ?.  (lte (met 3 txt) limit)  %.n
      (levy (trip txt) |=(ch=@ &((gte ch 32) (lte ch 126))))
    ++  native  =(our ~sampel-palnet)
    ++  domain  ^-(@t ?:(native 'sampel-palnet.bots.test' 'garden.test'))
    ++  peer  ^-(@t ?:(native 'garden.test' 'sampel-palnet.bots.test'))
    ++  mx  (cat 3 'mx.' domain)
    ++  in-domain
      |=  [box=@t suffix=@t]
      ^-  ?
      =/  at  (find "@" (trip box))
      ?~  at  %.n
      ?&  !=(0 u.at)
          (lte u.at 32)
          =(suffix (rsh [3 +(u.at)] box))
          (levy (trip (end [3 u.at] box)) |=(ch=@ |(&((gte ch 'a') (lte ch 'z')) &((gte ch '0') (lte ch '9')) =('-' ch))))
      ==
    ++  fresh  ^-(session [%new '' '' 0 0 0 ~])
    ++  idle   ^-(session [%idle '' '' 0 0 0 ~])
    ++  starts
      |=  [txt=@t pre=@t]
      ^-  ?
      =(pre (end [3 (met 3 pre)] txt))
    ::  Lab syntax only. Single ASCII addr-spec in angle brackets, no
    ::  source routes, display names, quoted strings or ESMTP parameters.
    ++  addr
      |=  txt=@t
      ^-  (unit @t)
      =/  n  (met 3 txt)
      ?:  |((lth n 2) (gth n 256))  ~
      ?.  &(=('<' (end 3 txt)) =('>' (rsh [3 (dec n)] txt)))  ~
      =/  a=@t  (cut 3 [1 (sub n 2)] txt)
      ?:  =('' a)  `a
      =/  t  (trip a)
      ?.  %+  levy  t
          |=  ch=@
          |(&((gte ch 'a') (lte ch 'z')) &((gte ch 'A') (lte ch 'Z')) &((gte ch '0') (lte ch '9')) ?=(?(%'.' %'+' %'-' %'_' %'@') ch))
        ~
      =/  at  (find "@" t)
      ?~  at  ~
      ?:  |(=(0 u.at) =(+(u.at) (lent t)))  ~
      ?^  (find "@" (slag +(u.at) t))  ~
      `a
    --
=|  smtp-state
=*  state  -
|=  [now=@da eny=@uvJ rof=roof]
=*  smtp-gate  .
^?
|%
++  call
  |=  [hen=duct dud=(unit goof) wrapped=(hobo task)]
  ^-  [(list move) _smtp-gate]
  ?^  dud  [~ smtp-gate]
  ::  A local agent cannot invent network input via %meta.
  =/  =task  ((harden task) wrapped)
  ?:  ?=(%post -.task)
    ?.  ?=([[%gall %use %mail @ @ %post ~] *] hen)  [~ smtp-gate]
    ?.  =((scot %p our) i.t.t.t.t.i.hen)  [~ smtp-gate]
    (post j.task)
  ?.  =(hen ~[//smtp])  [~ smtp-gate]
  ?+    -.task  [~ smtp-gate]
      %born
    =.  hey  hen
    =.  con  ~
    =.  secure  ~
    =.  extended  ~
    =^  moves  smtp-gate  lost
    [[[hen %give %live ~] moves] smtp-gate]
      %open
    (answer id.task fresh (rap 3 ~['220 ' mx ' ESMTP']))
      %secu
    ?:  =(0 id.task)
      ?~  client  [~ smtp-gate]
      ?.  =(%tls phase.u.client)  lost
      (cmd [%again j.u.client] (cat 3 'EHLO ' mx))
    ::  RFC 3207 section 4.2. Discard pre-handshake SMTP state.
    =.  extended  (~(del in extended) id.task)
    =.  secure  (~(put in secure) id.task)
    (answer id.task fresh '')
      %shut
    ?:  =(0 id.task)  lost
    =.  secure  (~(del in secure) id.task)
    =.  extended  (~(del in extended) id.task)
    [~ smtp-gate(con (~(del by con) id.task))]
      %many
    =/  got  (~(get by con) id.task)
    ?~  got  [~ smtp-gate]
    ?.  ?=(?(%data %drain) stage.u.got)  [~ smtp-gate]
    (collect-data id.task u.got rows.task)
      %line
    ?:  =(0 id.task)  (client-line txt.task)
    =/  got  (~(get by con) id.task)
    ?~  got  [~ smtp-gate]
    (feed id.task u.got txt.task)
  ==
::  During DATA, grant a bounded read of complete lines. The driver never
::  crosses a dot terminator and does not wait to fill a batch.
++  answer
  |=  [id=@ud s=session txt=@t]
  ^-  [(list move) _smtp-gate]
  =.  con  (~(put by con) id s)
  ?:  ?=(?(%data %drain) stage.s)
    [[hey %give %read id txt]~ smtp-gate]
  [[hey %give %send id %.n txt]~ smtp-gate]
++  collect-data
  |=  [id=@ud s=session rows=(list @t)]
  ^-  [(list move) _smtp-gate]
  =/  blank  idle
  |-
  ^-  [(list move) _smtp-gate]
  ?~  rows  (answer id s '')
  =/  txt  i.rows
  ?:  =('.' txt)
    ?>  ?=(~ t.rows)
    ?:  =(%drain stage.s)  (answer id idle '552 Message too large')
    (deposit id s)
  ?:  =(%drain stage.s)  $(rows t.rows)
  =/  line=@t  ?:  =('.' (end 3 txt))  (rsh 3 txt)
               txt
  =/  n  (met 3 line)
  =/  plus  (add size.s (add 2 n))
  ?:  |((gth plus 16.384) (gth n 998) (gte count.s 256))
    $(s blank(stage %drain), rows t.rows)
  $(s s(size plus, count +(count.s), lines [line lines.s]), rows t.rows)
++  feed
  |=  [id=@ud s=session txt=@t]
  ^-  [(list move) _smtp-gate]
  =/  blank  idle
  ?:  =(%pending stage.s)  [~ smtp-gate]
  ?:  ?=(?(%data %drain) stage.s)  (collect-data id s ~[txt])
  ?:  (gth (met 3 txt) 510)  (answer id s '500 Command too long')
  =/  cmd  (crip (cass (trip txt)))
  ?:  =('quit' cmd)
    [[hey %give %send id %.y '221 Closing connection']~ smtp-gate(con (~(del by con) id))]
  ?:  =('noop' cmd)  (answer id s '250 OK')
  ?:  =('rset' cmd)  (answer id ?:(=(%new stage.s) fresh idle) '250 Reset')
  ?:  |((starts cmd 'helo ') (starts cmd 'ehlo '))
    ?:  (lte (met 3 cmd) 5)  (answer id s '501 Expected domain')
    =.  extended  (~(del in extended) id)
    ?.  (starts cmd 'ehlo ')  (answer id idle (cat 3 '250 ' mx))
    =.  extended  (~(put in extended) id)
    ?:  (~(has in secure) id)  (answer id idle (cat 3 '250 ' mx))
    (answer id idle (rap 3 ~['250-' mx '\0d\0a250 STARTTLS']))
  ?:  =('starttls' cmd)
    ?:  (~(has in secure) id)  (answer id s '503 TLS already active')
    ?.  &((~(has in extended) id) =(%idle stage.s))
      (answer id s '503 Issue EHLO before STARTTLS and outside a transaction')
    [[hey %give %stls id '220 Begin TLS']~ smtp-gate]
  ?:  =(%new stage.s)  (answer id s '503 Send HELO or EHLO first')
  ?:  (starts cmd 'mail from:')
    ?.  =(%idle stage.s)  (answer id s '503 Transaction already started')
    =/  rev  (addr (rsh [3 10] txt))
    ?~  rev  (answer id s '501 Invalid reverse path')
    (answer id blank(stage %from, sender u.rev) '250 Sender OK')
  ?:  (starts cmd 'rcpt to:')
    ?:  =(%rcpt stage.s)  (answer id s '452 One recipient per transaction')
    ?.  =(%from stage.s)  (answer id s '503 Need MAIL first')
    =/  dest  (addr (rsh [3 8] cmd))
    ?~  dest  (answer id s '501 Invalid forward path')
    ?.  (in-domain u.dest domain)
      (answer id s '550 Unknown local recipient or relay denied')
    ::  %mail is the only directory. A change after RCPT invalidates this
    ::  transaction, even if the address has already been enabled again.
    =/  recipient  u.dest
    =/  entry  (rof [~ ~] /smtp %gx [our %mail da+now] /v1/accept/[recipient]/noun)
    ?~  entry  (answer id s '451 Mailbox unavailable')
    ?~  u.entry  (answer id s '451 Mailbox unavailable')
    =/  version  !<(@ud q.u.u.entry)
    ?:  =(0 version)  (answer id s '550 Unknown local recipient or relay denied')
    (answer id s(stage %rcpt, dest recipient, epoch version) '250 Recipient OK')
  ?:  =('data' cmd)
    ?.  =(%rcpt stage.s)  (answer id s '503 Need RCPT first')
    (answer id s(stage %data) '354 End with <CRLF>.<CRLF>')
  (answer id s '502 Command not implemented')
::  Commit one envelope through Gall. No success response until the ack.
++  deposit
  |=  [id=@ud s=session]
  ^-  [(list move) _smtp-gate]
  =/  live  (rof [~ ~] /smtp %gu [our %mail da+now] /$)
  ?~  live  (answer id idle '451 Mailbox unavailable')
  ?~  u.live  (answer id idle '451 Mailbox unavailable')
  ?.  !<(? q.u.u.live)  (answer id idle '451 Mailbox unavailable')
  =.  seq  +(seq)
  =/  uid=@t  (cat 3 'native-' (scot %ud seq))
  =/  letter  [uid dest.s epoch.s sender.s (flop lines.s)]
  =/  put=move
    [hey %pass /deposit/(scot %ud id) %g %deal [our our /smtp] %mail %poke %noun !>(letter)]
  [[put]~ smtp-gate(con (~(put by con) id s(stage %pending, lines ~)))]
++  take
  |=  [tea=wire hen=duct dud=(unit goof) hin=sign]
  ^-  [(list move) _smtp-gate]
  ?.  ?=([%deposit @ ~] tea)  [~ smtp-gate]
  =/  id  (slav %ud i.t.tea)
  =/  got  (~(get by con) id)
  ?~  got  [~ smtp-gate]
  ?.  =(%pending stage.u.got)  [~ smtp-gate]
  ?^  dud  (answer id idle '451 Local delivery failed')
  ?.  ?=(%poke-ack -.p.hin)  [~ smtp-gate]
  ?^  p.p.hin  (answer id idle '451 Mailbox declined message')
  (answer id idle '250 Stored on planet')
::  One bounded client exchange to the other planet. Sender, recipient,
::  headers and body are frozen by the Gall agent before dispatch.
++  post
  |=  j=job
  ^-  [(list move) _smtp-gate]
  ?^  client  [[(report uid.j %failed)]~ smtp-gate]
  ?.  ?&  (in-domain src.j domain)
          (in-domain dst.j peer)
          !=(src.j dst.j)
          (printable uid.j 64)
          (printable subject.j 480)
          (printable parent.j 240)
          (lte (met 3 body.j) 1.600)
          (levy (trip body.j) |=(c=@ |(=(10 c) =(9 c) &((gte c 32) !=(c 127)))))
          !=('' body.j)
      ==
    [[(report uid.j %failed)]~ smtp-gate]
  [[hey %give %dial ~]~ smtp-gate(client `[%greet j])]
++  report
  |=  [uid=@t result=outcome]
  ^-  move
  =/  receipt  [%receipt uid result]
  [hey %pass /reported %g %deal [our our /smtp] %mail %poke %noun !>(receipt)]
++  lost
  ^-  [(list move) _smtp-gate]
  ?~  client  [~ smtp-gate]
  =/  tx  u.client
  =/  verdict=outcome  ?:(=(%commit phase.tx) %uncertain %failed)
  [[(report uid.j.tx verdict)]~ smtp-gate(client ~)]
++  cmd
  |=  [tx=exchange text=@t]
  ^-  [(list move) _smtp-gate]
  [[hey %give %send 0 %.n text]~ smtp-gate(client `tx)]
++  finish
  |=  [j=job verdict=outcome]
  ^-  [(list move) _smtp-gate]
  :_  smtp-gate(client ~)
  :~  (report uid.j verdict)
      [hey %give %send 0 %.y 'QUIT']
  ==
++  client-line
  |=  txt=@t
  ^-  [(list move) _smtp-gate]
  ?~  client  [~ smtp-gate]
  =/  tx  u.client
  =/  j  j.tx
  =/  code  (end [3 4] txt)
  ::  Strictly require the lab peer's two-line STARTTLS offer.
  =/  expected=@t
    ?+  phase.tx  '250 '
        %greet  '220 '
        %hello  '250-'
        %start  '220 '
        %body   '354 '
    ==
  ?.  =(code expected)
    ::  Explicit 4xx/5xx means the peer declined responsibility. A lost
    ::  final reply is uncertain and requires separate reconciliation.
    ?:  ?=(?(%'4' %'5') (end 3 txt))  (finish j %failed)
    (finish j ?:(=(%commit phase.tx) %uncertain %failed))
  ?-    phase.tx
      %greet  (cmd [%hello j] (cat 3 'EHLO ' mx))
      %hello  (cmd [%offer j] '')
      %offer
    ?.  =('250 STARTTLS' txt)  (finish j %failed)
    (cmd [%start j] 'STARTTLS')
      %start
    [[hey %give %stls 0 '']~ smtp-gate(client `[%tls j])]
      %tls    (finish j %failed)
      %again  (cmd [%sender j] (rap 3 ~['MAIL FROM:<' src.j '>']))
      %sender  (cmd [%dest j] (rap 3 ~['RCPT TO:<' dst.j '>']))
      %dest   (cmd [%body j] 'DATA')
      %body
    ::  Vere base64-encodes the body for the wire before signing.
    =/  parts=(list @t)
      :~  (cat 3 'From: ' src.j)
          (cat 3 'To: ' dst.j)
          (rap 3 ~['Message-ID: <mail-' uid.j '@' domain '>'])
          (cat 3 'Subject: ' subject.j)
          'Content-Type: text/plain; charset=utf-8'
          'Content-Transfer-Encoding: base64'
          ''
          body.j
      ==
    =.  parts  ?:  =('' parent.j)  parts
               [(cat 3 'In-Reply-To: ' parent.j) parts]
    =/  framed  (rap 3 (turn parts |=(a=@t (cat 3 a '\0d\0a'))))
    ::  Ask Vere to add Date and a domain signature before writing DATA.
    [[hey %give %sign 0 %.n (cat 3 framed '.')]~ smtp-gate(client `[%commit j])]
      %commit  (finish j %accepted)
  ==
++  load
  |=  old=smtp-state
  ^+  smtp-gate
  smtp-gate(state old)
++  scry
  ^-  roon
  |=  [lyc=gang pov=path car=term bem=beam]
  ^-  (unit (unit cage))
  ~
++  stay  state
--
