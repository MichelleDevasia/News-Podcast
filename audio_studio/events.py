"""Optional audio-only progress hooks. Callers own persistence and transport."""
def notify(callback,stage,message,completed=None,total=None):
 if callback is not None:callback(stage,message,completed,total)
