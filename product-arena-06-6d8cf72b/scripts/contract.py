"""Inspect common output contracts. Free-form instructions still need review."""
import re

def schema(contract):
    for _ in range(5):
        if not isinstance(contract,dict):
            break
        nested=next((contract[k] for k in ("json_schema","schema","output_schema","result.json")
                     if isinstance(contract.get(k),dict)),None)
        if nested is None:
            break
        contract=nested
    return contract


def required(contract):
    obj=schema(contract)
    if isinstance(obj,dict):
        keys=next((obj[k] for k in ("required","required_fields","fields","properties")
                   if isinstance(obj.get(k),(dict,list))),None)
        if keys is None:
            meta={"type","description","example","examples","instructions","title","version","format","notes",
                  "optional","schema_version","constraints","output_file","additionalProperties"}
            keys={k:v for k,v in obj.items() if k not in meta and not k.startswith("$")}
    else:
        keys=obj
    if isinstance(keys,dict):
        keys=[k for k,v in keys.items() if not isinstance(v,dict) or v.get("required") is not False]
    fields=[]
    for item in keys if isinstance(keys,list) else []:
        if isinstance(item,dict):
            if item.get("required") is False:
                continue
            item=item.get("name") or item.get("field") or item.get("key")
        if isinstance(item,str) and re.fullmatch(r"[^\s,，:：]{1,100}",item):
            fields.append(item)
    return list(dict.fromkeys(fields))


def validate(value,definition,path,errors):
    if not isinstance(definition,dict):
        return
    typ=definition.get("type")
    actual={dict:"object",list:"array",str:"string",int:"integer",float:"number",bool:"boolean",type(None):"null"}.get(type(value))
    allowed=typ if isinstance(typ,list) else [typ]
    if typ and actual not in allowed and not (actual=="integer" and "number" in allowed):
        errors.append(f"{path} is {actual}, expected {typ}")
        return
    if "enum" in definition and value not in definition["enum"]:
        errors.append(f"{path} is outside its enum")
    if isinstance(value,dict):
        props=definition.get("properties",{})
        if not isinstance(props,dict):
            return
        for key in definition.get("required",[]) if isinstance(definition.get("required"),list) else []:
            if isinstance(key,str) and key not in value:
                errors.append(f"Missing {path}.{key}")
        for key,x in value.items():
            if definition.get("additionalProperties") is False and key not in props:
                errors.append("Unexpected "+path+"."+key)
            if key in props:
                validate(x,props[key],path+"."+key,errors)
    if isinstance(value,list):
        if len(value)<definition.get("minItems",0) or len(value)>definition.get("maxItems",len(value)):
            errors.append(f"{path} has wrong length")
        for i,x in enumerate(value):
            validate(x,definition.get("items"),f"{path}[{i}]",errors)
    if isinstance(value,str) and len(value)<definition.get("minLength",0):
        errors.append(f"{path} too short")
