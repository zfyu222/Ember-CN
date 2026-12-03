.intel_syntax noprefix
.code32
.text
    /* EBX holds the original heap copy. EBP is the game's wrap frame. */
    call image_base
image_base:
    pop edx
    sub edx, WRAP_RVA + (image_base - .text)
    push dword ptr [edx + 0x2611f0] /* Saved deleter, below C arguments */
    lea eax, [edx + 0x233400]     /* Original caption allocator */
    push eax
    lea eax, [edx + 0x8ff90]      /* TextArea width, including scale */
    push eax
    mov ecx, [ebp - 0x870]
    push dword ptr [ecx + 0x40]
    push ecx
    push ebx
    call _wrap_cjk
    add esp, 20
    pop edx
    test eax, eax
    jz legacy
    push ebx
    mov ebx, eax
    call edx                     /* Free the original using its own deleter. */
    add esp, 4
    .byte 0xe9
    .long 0x8fb9e - WRAP_RVA - (. - .text + 4)
legacy:
    xor edi, edi
    xor esi, esi
    mov [ebp - 0x86c], ebx
    .byte 0xe9
    .long 0x8fad8 - WRAP_RVA - (. - .text + 4)

.global party_lookup_entry
party_lookup_entry:
    call party_image_base
party_image_base:
    pop edx
    sub edx, WRAP_RVA + (party_image_base - .text)
    push edx
    push dword ptr [esp + 12]     /* Original selector */
    push dword ptr [esp + 12]     /* Original display name */
    call _match_party_member
    add esp, 12
    ret
