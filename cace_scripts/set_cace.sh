mkdir -p ~/.local/bin
ln -sf /foss/designs/cace_scripts/generate_mc_report.py ~/.local/bin/generate_mc_report
ln -sf /foss/designs/cace_scripts/generate_dc_sweep_report.py ~/.local/bin/generate_mc_report

cat << 'EOF' >> ~/.bashrc
_make_targets() {
    local cur="${COMP_WORDS[COMP_CWORD]}"
    local targets=$(make -qp 2>/dev/null | awk -F':' '/^[a-zA-Z0-9][^$#\/\t=]*:([^=]|$)/ {split($1,A,/ /);for(i in A)print A[i]}' | sort -u)
    COMPREPLY=( $(compgen -W "${targets}" -- "${cur}") )
}
complete -F _make_targets make
EOF
