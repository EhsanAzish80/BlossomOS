/* Qualification only. Password arrives through stdin, never argv or environment. */
#include <security/pam_appl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static char password[256];
static int converse(int n,const struct pam_message **messages,
                    struct pam_response **responses,void *unused) {
    (void)unused;
    struct pam_response *r=calloc((size_t)n,sizeof(*r));
    if(!r)return PAM_BUF_ERR;
    for(int i=0;i<n;i++) {
        if(messages[i]->msg_style==PAM_PROMPT_ECHO_OFF)r[i].resp=strdup(password);
        else if(messages[i]->msg_style==PAM_PROMPT_ECHO_ON)r[i].resp=strdup("blossom");
        else if(messages[i]->msg_style!=PAM_TEXT_INFO && messages[i]->msg_style!=PAM_ERROR_MSG) {
            for(int j=0;j<i;j++)free(r[j].resp);
            free(r);return PAM_CONV_ERR;
        }
    }
    *responses=r;return PAM_SUCCESS;
}
int main(int argc,char **argv) {
    if(argc!=2 || (strcmp(argv[1],"polkit-1") && strcmp(argv[1],"gdm-password")))return 2;
    if(!fgets(password,sizeof(password),stdin))return 2;
    password[strcspn(password,"\n")]=0;
    struct pam_conv conv={converse,NULL};
    pam_handle_t *handle=NULL;
    int result=pam_start(argv[1],"blossom",&conv,&handle);
    if(result==PAM_SUCCESS)result=pam_authenticate(handle,0);
    if(handle)pam_end(handle,result);
    memset(password,0,sizeof(password));
    printf("%d\n",result);
    return 0;
}
