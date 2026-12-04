import uuid

from fastapi import APIRouter, Depends, Path, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_session
from app.core.deps import get_principal
from app.core.http_security import ip_rate_limit
from app.core.permissions import Principal, require_permission
from app.modules.certificates import service
from app.modules.certificates.schemas import (
    CertificateDocument,
    CertificateOut,
    CertificateRules,
    DocumentIn,
    GroupCertificates,
    IssueIn,
    IssueOut,
    RevokeIn,
    VerifyOut,
)

certificates_router = APIRouter(tags=["certificates"])


@certificates_router.get("/certificates/rules", response_model=CertificateRules)
async def get_rules(
    _: Principal = Depends(require_permission("certificate.manage")),
    session: AsyncSession = Depends(get_session),
) -> CertificateRules:
    return await service.get_rules(session)


@certificates_router.put("/certificates/rules", response_model=CertificateRules)
async def put_rules(
    data: CertificateRules,
    principal: Principal = Depends(require_permission("certificate.manage")),
    session: AsyncSession = Depends(get_session),
) -> CertificateRules:
    return await service.set_rules(session, principal, data)


@certificates_router.get("/certificates/document", response_model=CertificateDocument)
async def get_document(
    _: Principal = Depends(require_permission("certificate.manage")),
    session: AsyncSession = Depends(get_session),
) -> CertificateDocument:
    """The centre's licence picture printed next to the QR code on every certificate."""
    return await service.get_document(session)


@certificates_router.put("/certificates/document", response_model=CertificateDocument)
async def put_document(
    data: DocumentIn,
    principal: Principal = Depends(require_permission("certificate.manage")),
    session: AsyncSession = Depends(get_session),
) -> CertificateDocument:
    return await service.set_document(session, principal, data)


@certificates_router.get(
    "/certificates/verify/{code}",
    response_model=VerifyOut,
    dependencies=[
        Depends(ip_rate_limit("verify", lambda: get_settings().public_rate_per_ip_per_minute))
    ],
)
async def verify(
    code: str = Path(max_length=20),
    session: AsyncSession = Depends(get_session),
) -> VerifyOut:
    """Public: check a certificate by its code. No login needed; limited per IP."""
    return await service.verify(session, code)


@certificates_router.get("/certificates/{cert_id}", response_model=CertificateOut)
async def get_certificate(
    cert_id: uuid.UUID,
    principal: Principal = Depends(require_permission("group.view")),
    session: AsyncSession = Depends(get_session),
) -> CertificateOut:
    return await service.get_certificate(session, principal, cert_id)


@certificates_router.post("/certificates/{cert_id}/revoke", response_model=CertificateOut)
async def revoke(
    cert_id: uuid.UUID,
    data: RevokeIn,
    principal: Principal = Depends(require_permission("certificate.manage")),
    session: AsyncSession = Depends(get_session),
) -> CertificateOut:
    return await service.revoke(session, principal, cert_id, data)


@certificates_router.get("/groups/{group_id}/certificates", response_model=GroupCertificates)
async def group_certificates(
    group_id: uuid.UUID,
    principal: Principal = Depends(require_permission("group.view")),
    session: AsyncSession = Depends(get_session),
) -> GroupCertificates:
    """Members with their attendance and result, whether they qualify, and any certificate."""
    return await service.group_certificates(session, principal, group_id)


@certificates_router.post(
    "/groups/{group_id}/certificates",
    response_model=IssueOut,
    status_code=status.HTTP_201_CREATED,
)
async def issue(
    group_id: uuid.UUID,
    data: IssueIn,
    principal: Principal = Depends(require_permission("certificate.manage")),
    session: AsyncSession = Depends(get_session),
) -> IssueOut:
    return await service.issue(session, principal, group_id, data)


@certificates_router.get("/me/certificates", response_model=list[CertificateOut])
async def my_certificates(
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> list[CertificateOut]:
    return await service.my_certificates(session, principal)


@certificates_router.get("/me/certificates/{cert_id}", response_model=CertificateOut)
async def my_certificate(
    cert_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> CertificateOut:
    return await service.my_certificate(session, principal, cert_id)
