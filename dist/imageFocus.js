function focusPicture()
{

    document.querySelectorAll("button.things-img").forEach(button=>
        {
            button.addEventListener("click",()=>
                {
                    button.classList.toggle("expanded");
                    button.classList.toggle("things-img");
                    
                });
        });

    document.querySelectorAll("pre").forEach(codeBlock=>
        {
            codeBlock.addEventListener("click",()=>
                {
                    codeBlock.classList.toggle("code-block-expanded");
                    codeBlock.classList.toggle("code-block");
                });
        });
}

document.querySelectorAll("code[data-src]").forEach(async (el) =>
    {
        const res = await fetch(el.dataset.src);
        el.textContent = await res.text();
        hljs.highlightElement(el);
    })

document.addEventListener("DOMContentLoaded",()=>
    {
        focusPicture();
    });

