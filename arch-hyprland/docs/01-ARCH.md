# 1. Установка Arch Linux

**Сценарий:** x86_64, UEFI, отдельный пустой диск, Btrfs, без шифрования,
без Windows/dual boot. Для другого сценария не применяй разметку ниже:
[официальная инструкция](https://wiki.archlinux.org/title/Installation_guide).

**Разметка и форматирование уничтожат данные выбранного диска.**
Это инструкция для новой установки, не для уже работающей системы.
Команды вводи по блокам. При ошибке остановись, не продолжай следующий шаг.

## 1. Подготовить флешку

1. Скачай ISO с <https://archlinux.org/download/>.
2. Проверь подпись по инструкции на странице загрузки.
3. Запиши ISO на флешку через Rufus в DD-режиме или Etcher. Флешка будет стёрта.
4. Отключи Secure Boot в UEFI.
5. Загрузи флешку в режиме UEFI, выбери `Arch Linux install medium`.

## 2. Проверить UEFI и интернет

```sh
cat /sys/firmware/efi/fw_platform_size
```

Должно быть `64`. Иначе перезагрузись в UEFI-режиме.
Ethernet: подключи кабель. Wi-Fi:

```text
iwctl
device list
station wlan0 scan
station wlan0 get-networks
station wlan0 connect "ИМЯ_СЕТИ"
exit
```

Вместо `wlan0` используй имя из `device list`. Пароль вводится по запросу.

```sh
ping -c 3 archlinux.org
timedatectl set-ntp true
lsblk -o NAME,SIZE,MODEL,TYPE,MOUNTPOINTS
```

## 3. Разметить только пустой целевой диск

В примере диск `/dev/nvme0n1`. **Сверь модель и размер. Не выбирай флешку.**
Замени имя диска во всех командах, если оно отличается.

```sh
cfdisk /dev/nvme0n1
```

Для пустого диска выбери `gpt`. Создай:

| Раздел | Размер | Тип |
|---|---|---|
| `/dev/nvme0n1p1` | 1 GiB | EFI System |
| `/dev/nvme0n1p2` | Всё оставшееся | Linux filesystem |

`Write` → `yes` → `Quit`. Если на диске есть нужные разделы — **не записывай изменения**.
Для SATA имена будут вида `/dev/sda1` и `/dev/sda2`, без `p`.

## 4. Создать файловые системы и смонтировать

**Следующие две команды стирают содержимое указанных разделов.**

```sh
mkfs.fat -F 32 /dev/nvme0n1p1
mkfs.btrfs /dev/nvme0n1p2
mount /dev/nvme0n1p2 /mnt
btrfs subvolume create /mnt/@
btrfs subvolume create /mnt/@home
umount /mnt
mount -o compress=zstd,subvol=@ /dev/nvme0n1p2 /mnt
mount --mkdir -o compress=zstd,subvol=@home /dev/nvme0n1p2 /mnt/home
mount --mkdir /dev/nvme0n1p1 /mnt/boot
lsblk -f
```

Проверь: корень — `/mnt`, домашний подтом — `/mnt/home`, EFI — `/mnt/boot`.

## 5. Установить базовую систему

```sh
pacstrap -K /mnt base linux linux-firmware btrfs-progs dosfstools \
  networkmanager sudo nano git man-db man-pages
genfstab -U /mnt >> /mnt/etc/fstab
cat /mnt/etc/fstab
arch-chroot /mnt
```

В `fstab` должны быть `/`, `/home`, `/boot`, без дубликатов.
Начиная со следующего шага команды выполняются **внутри chroot**.

## 6. Время, язык, имя компьютера

Пример часового пояса — `Europe/Moscow`. Выбери свой каталог в `/usr/share/zoneinfo`.

```sh
ln -sf /usr/share/zoneinfo/Europe/Moscow /etc/localtime
hwclock --systohc
nano /etc/locale.gen
```

Удали начальный `#` у двух строк:

```text
en_US.UTF-8 UTF-8
ru_RU.UTF-8 UTF-8
```

В nano: `Ctrl+O`, `Enter` — сохранить; `Ctrl+X` — выйти.

```sh
locale-gen
echo 'LANG=en_US.UTF-8' > /etc/locale.conf
echo 'KEYMAP=us' > /etc/vconsole.conf
echo 'archpc' > /etc/hostname
```

`archpc` — пример имени компьютера, его можно заменить.
Русская локаль нужна для календаря Waybar; раскладки в Hyprland — US/RU.

## 7. Пароли и пользователь

`user` — пример логина. Замени его одинаково в обеих командах:

```sh
passwd
useradd -m -G wheel -s /bin/bash user
passwd user
EDITOR=nano visudo
```

В `visudo` раскомментируй **только**:

```text
%wheel ALL=(ALL:ALL) ALL
```

Пароли при вводе не отображаются — это нормально.

## 8. Микрокод, загрузчик, службы

Узнай производителя:

```sh
lscpu | grep Vendor
```

Выполни **одну** команду: Intel — `pacman -S intel-ucode`,
AMD — `pacman -S amd-ucode`. В виртуальной машине можно пропустить.

```sh
mkinitcpio -P
bootctl install
ROOT_UUID=$(blkid -s UUID -o value /dev/nvme0n1p2)
test -n "$ROOT_UUID"
cat > /boot/loader/loader.conf <<'EOF'
default arch.conf
timeout 3
editor no
EOF
cat > /boot/loader/entries/arch.conf <<EOF
title Arch Linux
linux /vmlinuz-linux
initrd /initramfs-linux.img
options root=UUID=$ROOT_UUID rootflags=subvol=@ rw
EOF
cat /boot/loader/entries/arch.conf
systemctl enable NetworkManager systemd-timesyncd
```

Здесь снова замени `/dev/nvme0n1p2`, если у тебя другой корневой раздел.
В `options` после `UUID=` должен быть непустой UUID, а не имя устройства.
Не продолжай, если `bootctl` или `mkinitcpio` завершились с ошибкой.

## 9. Перезагрузка

```sh
exit
umount -R /mnt
reboot
```

Убери флешку. Войди под созданным обычным пользователем.

## 10. Интернет после установки

Кабель обычно работает сразу. Wi-Fi:

```sh
nmcli device wifi list
nmcli --ask device wifi connect "ИМЯ_СЕТИ"
ping -c 3 archlinux.org
```

Далее: [2. Установка конфига](02-DOTFILES.md).
