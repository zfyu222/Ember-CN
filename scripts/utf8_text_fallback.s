/* Ember's fastcall fallback receives an uninitialized Ogre::UTFString in ECX
   and a NUL-terminated byte string in EDX. Prefer valid UTF-8, leaving the
   original conversion for ASCII and legacy bytes. */
.intel_syntax noprefix
.code32
.text
    push ebx
    push esi
    push edi
    mov esi, ecx
    mov edi, edx
    mov eax, edx
scan:
    mov cl, byte ptr [eax]
    inc eax
    test cl, cl
    jz legacy
    jns scan

    call base
base:
    pop ebx
    sub ebx, FALLBACK_RVA + (base - .text)
    push 0
    push 0
    push -1
    push edi
    push 8
    push 65001
    call dword ptr [ebx + 0x261070]  /* MultiByteToWideChar */
    test eax, eax
    jz legacy
    push edi
    mov ecx, esi
    call dword ptr [ebx + 0x26153c]  /* UTFString(char const *) */

    /* The original converter expands a tab to one space. Ogre's const
       subscript returns a reference to the owned UTF-16 code unit. */
    push 9
    push edi
    call dword ptr [ebx + 0x2612ac]  /* strchr */
    add esp, 8
    test eax, eax
    jz finish
    xor edi, edi
normalize:
    mov ecx, esi
    call dword ptr [ebx + 0x261540]  /* UTFString::size */
    cmp edi, eax
    jae finish
    push edi
    mov ecx, esi
    call dword ptr [ebx + 0x261598]  /* UTFString::operator[] */
    cmp word ptr [eax], 9
    jne advance
    mov word ptr [eax], 32
advance:
    inc edi
    jmp normalize
finish:
    mov eax, esi
    pop edi
    pop esi
    pop ebx
    ret
legacy:
    mov ecx, esi
    mov edx, edi
    pop edi
    pop esi
    pop ebx
    push ebp                     /* Displaced original prologue. */
    mov ebp, esp
    push -1
    .byte 0xe9
    .long 0x8a2a5 - FALLBACK_RVA - (. - .text + 4)
