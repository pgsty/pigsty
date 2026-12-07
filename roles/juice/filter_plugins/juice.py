"""Parse JuiceFS format options using the same quoting rules as Ansible command."""

import shlex
from ansible.errors import AnsibleFilterError
from ansible.module_utils.common.text.converters import to_native, to_text


def juice_split_args(value):
    if value is None:
        return []
    try:
        return [to_text(arg) for arg in shlex.split(to_native(value))]
    except (TypeError, ValueError) as exc:
        raise AnsibleFilterError("invalid juice format options: %s" % to_native(exc))


class FilterModule(object):
    def filters(self):
        return {"juice_split_args": juice_split_args}
