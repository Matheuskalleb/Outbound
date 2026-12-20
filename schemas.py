from pydantic import BaseModel, Field, HttpUrl


class AnalyzeIn(BaseModel):
    url: HttpUrl


class ICP(BaseModel):
    product_summary: str
    value_proposition: str
    pains: list[str] = Field(default_factory=list)
    target_titles: list[str] = Field(default_factory=list)
    target_industries: list[str] = Field(default_factory=list)
    company_size_ranges: list[str] = Field(default_factory=list)  # ex: "11,50"
    keywords: list[str] = Field(default_factory=list)


class Lead(BaseModel):
    name: str
    title: str
    company: str
    company_domain: str | None = None
    email: str | None = None
    linkedin_url: str | None = None
    source: str = "mock"


class LeadsIn(BaseModel):
    icp: ICP
    limit: int = Field(default=25, ge=1, le=100)


class PipelineIn(BaseModel):
    url: HttpUrl
    limit: int = Field(default=25, ge=1, le=100)


# ---------- Fase 3: e-mails ----------
class GenerateEmailsIn(BaseModel):
    icp: ICP
    leads: list[Lead]
    sender_name: str
    sender_company: str
    language: str = "en"  # "en" ou "pt-BR"
    opt_out_text: str | None = None


class EmailDraft(BaseModel):
    id: int
    lead: Lead
    subject: str
    body: str
    hook: str | None = None  # fato específico do lead usado na personalização
    # pending | approved | rejected | sent | failed | replied | bounced | skipped
    status: str = "pending"
    created_at: str
    sent_at: str | None = None
    error: str | None = None
    gmail_thread_id: str | None = None


class EditDraftIn(BaseModel):
    subject: str | None = None
    body: str | None = None


class GenerateEmailsOut(BaseModel):
    drafts: list[EmailDraft]
    errors: list[str] = Field(default_factory=list)


# ---------- Fase 5: contas e cobrança ----------
class SignupIn(BaseModel):
    email: str
    invite_code: str | None = None


class CheckoutIn(BaseModel):
    pack: str
    success_url: str
    cancel_url: str


# ---------- Modo B: ativar sua base ----------
class PrepareIn(BaseModel):
    empresa: str          # empresa de quem vende
    vendedor: str         # nome de quem vai falar com o lead
    oferta: str           # o que está sendo oferecido, em 1-2 frases
    ids: list[int] | None = None
    temperature: str | None = "quente"   # quente | morno | frio | curioso
    limit: int = Field(default=20, ge=1, le=100)


class ContactEdit(BaseModel):
    call_script: str | None = None
    whatsapp_text: str | None = None
    email_subject: str | None = None
    email_body: str | None = None


class ContactStatusIn(BaseModel):
    status: str           # contatado | descartado
    suprimir: bool = False  # True = nunca mais contatar (opt-out)
