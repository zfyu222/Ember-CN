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

/* The original comparisons yield a Boolean in AL. Resume at their existing
   cleanup so stack ownership, actor selection and coordinates stay intact. */
.macro exact_party_hook name, selector, continuation, cleanup_state=0
.global \name
\name:
    .if \cleanup_state
        mov dword ptr [esp + 0x70], \cleanup_state
    .endif
    call 1f
1:
    pop edx
    sub edx, WRAP_RVA + (1b - .text)
    .if \selector == 0
        mov ecx, ebx
        cmp dword ptr [ebx + 20], 16
        cmovae ecx, dword ptr [ebx]
    .else
        lea ecx, [edx + \selector]
    .endif
    push edx
    push ecx
    push eax
    call _match_exact_party_member
    add esp, 12
    .byte 0xe9
    .long \continuation - WRAP_RVA - (. - .text + 4)
.endm

exact_party_hook nearby_party_entry, 0, 0x137e79
exact_party_hook coren_return_entry, 0x2947f8, 0x10d68b
exact_party_hook corra_return_entry, 0x2947f0, 0x10d71c
exact_party_hook zannon_return_entry, 0x294808, 0x10d780, 0x1b
