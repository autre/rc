source ~/.bashrc

export MOZ_ENABLE_WAYLAND=1
export GTK_IM_MODULE=simple

if [ -z "${DISPLAY}" ] && [ "${XDG_VTNR}" -eq 1 ]; then
    exec sway --unsupported-gpu
fi
