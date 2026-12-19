::  Standalone fixture for two new fake piers only. Local Khan, no web login.
::  Runs serially. There is no remote transport or arbitrary agent argument.
/-  spider
/+  strandio
=,  strand=strand:spider
^-  thread:spider
|=  input=vase
=/  m  (strand ,vase)
^-  form:m
;<  our=ship  bind:m  get-our:strandio
?>  |(=(~sampel-palnet our) =(~palnet-sampel our))
?>  ?=([~ @ @] q.input)
=/  args=[op=@t text=@t]  +.q.input
=/  path=path
  ?+  op.args  !!
      %poke   /v1/result/json
      %snapshot  /v1/snapshot/json
  ==
;<  ~  bind:m
  =/  m  (strand ,~)
  ^-  form:m
  ?.  =('poke' op.args)  (pure:m ~)
  =/  obj  (need (de:json:html text.args))
  (poke:strandio [our %mail] %json !>(obj))
=/  where  (weld /gx/mail path)
;<  res=json  bind:m  (scry:strandio json where)
(pure:m !>((scot %ux `@ux`(en:json:html res))))
