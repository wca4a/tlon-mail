"""Small bounded noun codec for the local %mail snapshot and action thread.
The two request nouns are fixed. There is no generic control API over HTTP.
"""
def atom(v):
    if isinstance(v,str): v=v.encode()
    if isinstance(v,bytes): return int.from_bytes(v,"little")
    return v

def data(v):
    return v.to_bytes((v.bit_length()+7)//8,"little")

def text(v):
    return data(v).decode()

def jam(seq):
    # These short request nouns contain only a fixed spine of cells and atoms.
    bits,off=0,0
    def put(value,n):
        nonlocal bits,off
        bits|=value<<off
        off+=n
    for i,item in enumerate(seq):
        if i+1<len(seq): put(1,2)
        v=atom(item)
        n=v.bit_length()
        put(0,1)
        if not n: put(1,1)
        else:
            k=n.bit_length()
            put(1<<k,k+1)
            put(n^(1<<(k-1)),k-1)
            put(v,n)
    return data(bits)

def cue(payload):
    refs={}
    offset=0
    def take(bits):
        nonlocal offset
        start=offset//8
        drop=offset%8
        if bits<0 or offset+bits>8*len(payload): raise ValueError("Truncated local response.")
        offset+=bits
        return (int.from_bytes(payload[start:(offset+7)//8],"little")>>drop)&((1<<bits)-1)
    def rub():
        k=0
        while not take(1):
            k+=1
            if k>30: raise ValueError("Oversize local atom.")
        return take((1<<(k-1))|take(k-1)) if k else 0
    # Use an explicit stack for long mailbox lists.
    stack=[]
    while True:
        pos=offset
        if not take(1):
            v=rub()
            refs[pos]=v
        elif take(1): v=refs[rub()]
        else:
            stack.append((pos,None))
            if len(stack)>100000: raise ValueError("Oversize local response.")
            continue
        while stack and stack[-1][1] is not None:
            pos,first=stack.pop()
            v=(first,v)
            refs[pos]=v
        if not stack: return v
        stack[-1]=(stack[-1][0],v)

def unroll(value,n):
    result=[]
    for _ in range(n):
        head,value=value
        result.append(head)
    return (*result,value)

def from_json(noun):
    if noun==0: return None
    tag,value=noun
    tag=text(tag)
    if tag=="s": return text(value)
    if tag=="b": return value==0
    if tag=="n": return int(text(value))
    if tag=="a":
        items=[]
        while value:
            first,value=value
            items.append(from_json(first))
        return items
    if tag=="o":
        result={}
        todo=[value]
        while todo:
            current=todo.pop()
            if current:
                (key,item),(left,right)=current
                result[text(key)]=from_json(item)
                todo.extend([left,right])
        return result
    raise ValueError("Expected %mail JSON.")

