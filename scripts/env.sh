# Source this file from bash or zsh to add the relocated toolchain to PATH.
if [ -n "${ZSH_VERSION:-}" ]; then
    TRICORE_TOOLCHAIN_ROOT="$(cd "$(dirname "${(%):-%x}")" && pwd)"
elif [ -n "${BASH_VERSION:-}" ]; then
    TRICORE_TOOLCHAIN_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
else
    echo 'Please source env.sh from bash or zsh.' >&2
    return 1
fi
export TRICORE_TOOLCHAIN_ROOT
case ":$PATH:" in
    *":$TRICORE_TOOLCHAIN_ROOT/bin:"*) ;;
    *) export PATH="$TRICORE_TOOLCHAIN_ROOT/bin:$PATH" ;;
esac
