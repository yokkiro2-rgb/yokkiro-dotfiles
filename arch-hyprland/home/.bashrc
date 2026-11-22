#
# ~/.bashrc
#

# If not running interactively, don't do anything
[[ $- != *i* ]] && return

alias ls='ls --color=auto'
alias grep='grep --color=auto'
alias vi='nvim'
alias vim='nvim'
export EDITOR='nvim'
export VISUAL='nvim'

# Soft Graphite prompt: use the terminal palette for folder, path and Git branch.
# Git's bundled helper handles branches, detached HEAD and repository states.
if [[ -r /usr/share/git/completion/git-prompt.sh ]]; then
    source /usr/share/git/completion/git-prompt.sh
fi
PROMPT_DIRTRIM=3
PS1='\n\[\e[94m\]  \[\e[39m\]\w'
if declare -F __git_ps1 >/dev/null; then
    PS1+='\[\e[90m\]$(__git_ps1 "   %s")'
fi
PS1+='\[\e[0m\]\n\[\e[94m\]❯\[\e[0m\] '

export PATH="$HOME/.local/bin:$PATH"
