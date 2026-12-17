#!/system/bin/sh

module_dir=${0%/*}
busybox=/system/bin/busybox_phh
tag=PipaGoogleNetwork

[ "$(getprop ro.product.vendor.device)" = pipa ] && [ -x "$busybox" ] || exit 1

work_dir=$(mktemp -d /data/local/tmp/pipa-gms-policy.XXXXXX) || exit 1
helper="$work_dir/gms-policy-helper.jar"
trap 'rm -f "$helper"; rmdir "$work_dir"' EXIT
cp "$module_dir/gms-policy-helper.jar" "$helper" || exit 1
chmod 755 "$work_dir" && chmod 644 "$helper" || exit 1

allow_play_services() {
    play_uid=$(pm list packages -U --user 0 com.google.android.gms |
        sed -n 's/^package:com\.google\.android\.gms uid:\([0-9][0-9]*\)$/\1/p')
    case "$play_uid" in
        ''|*[!0-9]*) return 1 ;;
    esac
    [ "$play_uid" -ge 10000 ] && [ "$play_uid" -lt 100000 ] || return 1
    [ "$(pm list packages --uid "$play_uid" | cut -d ' ' -f 1)" = package:com.google.android.gms ] ||
        return 1

    reply=$(service call network_management 1111 i32 1 i32 1 i32 "$play_uid" i32 1 i32 1) ||
        return 1
    case "$reply" in
        *'00000000 00000001'*) ;;
        *) return 1 ;;
    esac
    [ "$(CLASSPATH="$helper" "$busybox" setuidgid 1000 \
        /system/bin/app_process /system/bin PlayNetworkPolicy "$play_uid" allow)" = true ] || return 1
    log -t "$tag" "Allowed Google Play Services network access (UID $play_uid)"
}

if [ "$1" = --once ]; then
    allow_play_services
    exit $?
fi

for attempt in $(seq 1 60); do
    if [ "$(getprop sys.boot_completed)" = 1 ] && allow_play_services; then
        break
    fi
    sleep 5
done

for attempt in $(seq 1 60); do
    if dumpsys connectivity | awk '/^Active default network:/ { active = ($NF ~ /^[0-9]+$/ && $NF + 0 > 0) } END { exit !active }'; then
        sleep 20
        allow_play_services || log -p w -t "$tag" 'Could not restore Play Services network access'
        break
    fi
    sleep 5
done
