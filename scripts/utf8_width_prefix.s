/* Ember's width calculation repeatedly asks for the first N bytes. Return
   a terminated prefix of whole UTF-8 characters in its 2048-byte buffer.
   Signature: char *copy_width_prefix(char *dst, const char *src, size_t n). */
.intel_syntax noprefix
.code32
.text
.global copy_width_prefix
copy_width_prefix:
    push esi
    push edi
    push ebx
    mov edi, [esp + 16]
    mov esi, [esp + 20]
    mov ecx, [esp + 24]
    cmp ecx, 2047
    jbe next_character
    mov ecx, 2047

next_character:
    test ecx, ecx
    jz finish
    movzx eax, byte ptr [esi]
    test al, al
    jz finish
    mov edx, 1
    cmp al, 0x80
    jb copy_character
    cmp al, 0xc2
    jb finish
    inc edx
    cmp al, 0xe0
    jb check_length
    inc edx
    cmp al, 0xf0
    jb check_length
    inc edx
    cmp al, 0xf4
    ja finish

check_length:
    cmp ecx, edx
    jb finish
    movzx ebx, byte ptr [esi + 1]
    cmp bl, 0x80
    jb finish
    cmp bl, 0xbf
    ja finish
    cmp al, 0xe0
    jne check_surrogate
    cmp bl, 0xa0
    jb finish
check_surrogate:
    cmp al, 0xed
    jne check_four_byte_min
    cmp bl, 0x9f
    ja finish
check_four_byte_min:
    cmp al, 0xf0
    jne check_four_byte_max
    cmp bl, 0x90
    jb finish
check_four_byte_max:
    cmp al, 0xf4
    jne check_remaining
    cmp bl, 0x8f
    ja finish
check_remaining:
    mov ebx, 2
continuation:
    cmp ebx, edx
    jae copy_character
    movzx eax, byte ptr [esi + ebx]
    cmp al, 0x80
    jb finish
    cmp al, 0xbf
    ja finish
    inc ebx
    jmp continuation

copy_character:
    sub ecx, edx
copy_byte:
    mov al, [esi]
    mov [edi], al
    inc esi
    inc edi
    dec edx
    jnz copy_byte
    jmp next_character

finish:
    mov byte ptr [edi], 0
    mov eax, [esp + 16]
    pop ebx
    pop edi
    pop esi
    ret
